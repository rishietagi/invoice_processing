"use client";

import { useEffect, useRef, useState } from "react";
import { api, type RunSummary, type Stage } from "@/lib/api";

export interface RunStream {
  run: RunSummary | null;
  order: { code: string; name: string }[];
  stages: Record<string, Stage>;
  mode: "live" | "replay" | "tail" | null;
  done: boolean;
  error: string | null;
}

/** Subscribes to the run's server-sent events. The server executes, replays or tails the run;
 *  every stage it sends has already been saved, so a refresh simply picks up where it was. */
const EMPTY: RunStream = { run: null, order: [], stages: {}, mode: null, done: false, error: null };

export function useRunStream(id: string | number): RunStream {
  // State is tagged with the run it belongs to, so navigating to another run starts clean
  // without resetting state inside the effect.
  const [state, setState] = useState<RunStream & { forId: string }>({ ...EMPTY, forId: String(id) });
  const doneRef = useRef(false);

  useEffect(() => {
    doneRef.current = false;
    const forId = String(id);
    const source = new EventSource(api.eventsUrl(id));
    const update = (patch: (s: RunStream) => Partial<RunStream>) =>
      setState((s) => {
        const base = s.forId === forId ? s : { ...EMPTY, forId };
        return { ...base, ...patch(base) };
      });

    source.addEventListener("init", (e) => {
      const data = JSON.parse((e as MessageEvent).data);
      update(() => ({ run: data.run, order: data.stages, mode: data.mode, error: null }));
    });
    source.addEventListener("stage", (e) => {
      const stage: Stage = JSON.parse((e as MessageEvent).data);
      update((s) => ({ stages: { ...s.stages, [stage.code]: stage } }));
    });
    source.addEventListener("complete", (e) => {
      const data = JSON.parse((e as MessageEvent).data);
      doneRef.current = true;
      source.close();
      update(() => ({ run: data.run, done: true }));
    });
    source.addEventListener("error", (e) => {
      const message = e instanceof MessageEvent && e.data ? JSON.parse(e.data).message : null;
      if (message) {
        update(() => ({ error: message }));
      } else if (!doneRef.current && source.readyState === EventSource.CLOSED) {
        update(() => ({ error: "Lost the connection to the checking service. Refresh to resume." }));
      }
      // Otherwise the browser reconnects by itself, and the server resumes from the saved stages.
    });

    return () => source.close();
  }, [id]);

  return state.forId === String(id) ? state : EMPTY;
}
