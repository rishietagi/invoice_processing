import Link from "next/link";

/** Turns every "RUN-0001" in a message into a link to that run, so "compare with RUN-0001"
 *  is one click away. Matching is case-insensitive because AI explanations sometimes lower-case it. */
export function Linkified({ text }: { text: string }) {
  const parts = text.split(/(\bRUN-\d{4,}\b)/i);
  return (
    <>
      {parts.map((part, i) => {
        const match = /^RUN-(\d{4,})$/i.exec(part);
        return match ? (
          <Link key={i} href={`/runs/${Number(match[1])}`} className="font-medium text-ink underline decoration-rule-strong underline-offset-2 hover:decoration-ink">
            {part.toUpperCase()}
          </Link>
        ) : (
          <span key={i}>{part}</span>
        );
      })}
    </>
  );
}
