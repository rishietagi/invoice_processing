"use client";

import { useEffect, useState } from "react";

type Check = { label: string; path: string };
type Result = { ok: boolean; detail: string };

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

const CHECKS: Check[] = [
  { label: "Backend API", path: "/health" },
  { label: "Database", path: "/health/db" },
];

export function BackendStatus() {
  const [results, setResults] = useState<Record<string, Result>>({});

  useEffect(() => {
    for (const check of CHECKS) {
      fetch(`${API_URL}${check.path}`)
        .then(async (res) => {
          const body = await res.json();
          setResults((prev) => ({
            ...prev,
            [check.path]: { ok: res.ok && body.status === "ok", detail: body.detail ?? "" },
          }));
        })
        .catch(() =>
          setResults((prev) => ({
            ...prev,
            [check.path]: { ok: false, detail: `Cannot reach ${API_URL}` },
          })),
        );
    }
  }, []);

  return (
    <ul className="space-y-2">
      {CHECKS.map((check) => {
        const result = results[check.path];
        const state = !result ? "checking…" : result.ok ? "connected" : "not connected";
        const colour = !result ? "text-zinc-500" : result.ok ? "text-emerald-600" : "text-red-600";
        return (
          <li key={check.path} className="flex items-baseline gap-3 text-sm">
            <span className="w-28 font-medium">{check.label}</span>
            <span className={colour}>{state}</span>
            {result?.detail && <span className="text-zinc-500">{result.detail}</span>}
          </li>
        );
      })}
    </ul>
  );
}
