import { BackendStatus } from "./backend-status";

// Placeholder only: the real run view + dashboard are designed in Phase 7.
export default function Home() {
  return (
    <main className="mx-auto flex w-full max-w-2xl flex-1 flex-col justify-center gap-6 px-8 py-24">
      <div>
        <p className="text-xs font-medium uppercase tracking-widest text-zinc-500">
          Invoice → PO decision engine
        </p>
        <h1 className="mt-2 text-2xl font-semibold tracking-tight">Setup check</h1>
      </div>
      <BackendStatus />
    </main>
  );
}
