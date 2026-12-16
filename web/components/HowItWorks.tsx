import { FileSearch, PenLine, Search, Send, type LucideIcon } from "lucide-react";

const STEPS: [LucideIcon, string, string][] = [
  [Search, "Search", "Find small companies for an industry and a city."],
  [FileSearch, "Research", "Read each website. Every fact keeps its source."],
  [PenLine, "Write the email", "A short draft that links one fact to your CV, then a checklist."],
  [Send, "Approve and send yourself", "You check it and send it. Job Scout never sends anything."],
];

/** The four steps of the app, as a quiet strip. An ordered list, because the order is the point. */
export function HowItWorks() {
  return (
    <section aria-labelledby="how-it-works">
      <h2 id="how-it-works" className="text-sm font-semibold text-pencil">
        How it works
      </h2>
      <ol className="mt-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {STEPS.map(([Icon, title, text], n) => (
          <li key={title} className="flex gap-3 rounded-xl bg-sheet/60 p-4">
            <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-verdigris-soft text-verdigris">
              <Icon size={17} aria-hidden />
            </span>
            <span>
              <span className="block text-sm font-bold">
                <span className="text-pencil">{n + 1}.</span> {title}
              </span>
              <span className="mt-0.5 block text-xs text-pencil">{text}</span>
            </span>
          </li>
        ))}
      </ol>
    </section>
  );
}
