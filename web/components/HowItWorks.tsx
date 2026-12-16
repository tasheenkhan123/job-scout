import { FileSearch, PenLine, Search, Send, type LucideIcon } from "lucide-react";

// Written to "you": short, warm, a little playful. Each line still says exactly what the step does.
const STEPS: [LucideIcon, string, string][] = [
  [Search, "Search", "Pick an industry and a city. We find the small companies hiding behind the big names."],
  [FileSearch, "Research", "We read their website so you don't have to. Every fact comes with its receipt."],
  [PenLine, "Write the email", "A short note that ties one real thing about them to your CV. Checked before you see it."],
  [Send, "Approve and send yourself", "You read it, tweak it, send it from your own inbox. We never send a thing."],
];

/** The four steps of the app. An ordered list, because the order is the point. */
export function HowItWorks() {
  return (
    <section aria-labelledby="how-it-works">
      <h2 id="how-it-works" className="text-sm font-semibold text-pencil">
        How it works
      </h2>
      <ol className="mt-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {STEPS.map(([Icon, title, text], n) => (
          <li key={title} className="relative overflow-hidden rounded-xl border border-rule/70 bg-sheet p-4 shadow-card">
            {/* The step number, big and faint in the corner: a page number on the letter, not a badge to read. */}
            <span aria-hidden className="absolute right-3 top-1 font-letter text-4xl text-rule">
              {n + 1}
            </span>
            <span className="flex h-9 w-9 items-center justify-center rounded-lg bg-verdigris-soft text-verdigris">
              <Icon size={17} aria-hidden />
            </span>
            <h3 className="mt-3 text-sm font-bold">
              <span className="sr-only">Step {n + 1}: </span>
              {title}
            </h3>
            <p className="mt-1 text-xs text-pencil">{text}</p>
          </li>
        ))}
      </ol>
    </section>
  );
}
