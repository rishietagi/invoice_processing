import { Suspense } from "react";
import { RunView } from "./run-view";

// The run id comes from the URL, which is only known per request, so the live view streams in
// behind a Suspense boundary (Next.js 16 instant navigations).
export default function RunPage() {
  return (
    <Suspense fallback={<p className="mx-auto w-full max-w-[1280px] px-6 py-8 text-ink-2">Opening the invoice…</p>}>
      <RunView />
    </Suspense>
  );
}
