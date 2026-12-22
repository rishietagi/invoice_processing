"""Rehearsal tool: runs every demo invoice in samples/ IN ORDER through the real API, then prints a
verdict table. Use on a freshly reset database to reproduce the demo exactly.

    python -m scripts.setup_db --reset
    python -m scripts.run_samples                 # all samples
    python -m scripts.run_samples 01 02           # only samples whose names start with these prefixes

Starts its own API server on a spare port (no need to run uvicorn separately).
"""

import json
import sys
import threading
import time
import urllib.request
import uuid

import uvicorn

from app.config import REPO_ROOT

SAMPLES_DIR = REPO_ROOT / "samples"
PORT = 8799


def upload(base: str, name: str) -> dict:
    pdf = (SAMPLES_DIR / name).read_bytes()
    boundary = uuid.uuid4().hex
    body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{name}\"\r\n"
            f"Content-Type: application/pdf\r\n\r\n").encode() + pdf + f"\r\n--{boundary}--\r\n".encode()
    request = urllib.request.Request(f"{base}/runs", data=body,
                                     headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    return json.loads(urllib.request.urlopen(request).read())


def main() -> None:
    prefixes = tuple(sys.argv[1:])
    names = sorted(p.name for p in SAMPLES_DIR.glob("*.pdf") if not prefixes or p.name.startswith(prefixes))
    server = uvicorn.Server(uvicorn.Config("app.main:app", host="127.0.0.1", port=PORT, log_level="warning"))
    threading.Thread(target=server.run, daemon=True).start()
    while not server.started:
        time.sleep(0.1)
    base = f"http://127.0.0.1:{PORT}"

    for name in names:
        created = upload(base, name)
        started = time.perf_counter()
        with urllib.request.urlopen(f"{base}/runs/{created['id']}/events", timeout=300) as stream:
            for _ in stream:
                pass
        detail = json.loads(urllib.request.urlopen(f"{base}/runs/{created['id']}").read())
        run = detail["run"]
        reasons = sorted({r["code"] for s in detail["stages"] for r in s["rules"] if r["outcome"] in ("hold", "reject")})
        print(f"{run['display_id']}  {name:<44} {run['system_verdict'].upper():<8} {', '.join(reasons) or '-':<28} "
              f"{time.perf_counter() - started:4.0f}s", flush=True)

    server.should_exit = True


if __name__ == "__main__":
    main()
