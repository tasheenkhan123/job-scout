import { FileSearch, PenLine, Search, Send, type LucideIcon } from "lucide-react";

// Written to "you": short, warm, a little playful. Each line still says exactly what the step does.
const STEPS: [LucideIcon, string, string][] = [
  [Search, "Search", "Pick an industry and a city. We find the small companies hiding behind the big names."],
  [FileSearch, "Research", "We read their website so you don't have to. Every fact comes with its receipt."],
  [PenLine, "Write the email", "A short note that ties one real thing about them to your CV. Checked before you see it."],
  [Send, "Send it yourself", "You read it, tweak it, send it from your own inbox. We never send a thing."],
];

/**
 * The four steps as stops on an airmail route: a dashed line carries you from one to the next, so the order
 * shows without numbering. Across on wide screens, down on phones. The last stop (you send it) is filled in:
 * it's where the route ends. No boxes: it's a quiet explainer, not something to click.
 */
export function HowItWorks() {
  return (
    <section aria-labelledby="how-it-works">
      <h2 id="how-it-works" className="font-letter text-xl font-semibold">
        How it works
      </h2>
      <ol className="mt-5 grid gap-6 lg:grid-cols-4 lg:gap-5">
        {STEPS.map(([Icon, title, text], k) => {
          const last = k === STEPS.length - 1;
          return (
            <li key={title} className="relative flex gap-4 lg:block">
              {!last && (
                <>
                  {/* down to the next stop (phones), or across to it (wide screens) */}
                  <span aria-hidden className="absolute -bottom-6 left-5 top-12 border-l-2 border-dashed border-rule lg:hidden" />
                  <span aria-hidden className="absolute -right-5 left-14 top-5 hidden border-t-2 border-dashed border-rule lg:block" />
                </>
              )}
              <span
                className={`relative flex h-10 w-10 shrink-0 items-center justify-center rounded-full ${
                  last ? "bg-verdigris text-white" : "border-2 border-verdigris/30 bg-sheet text-verdigris"
                }`}
              >
                <Icon size={17} aria-hidden />
              </span>
              <div className="lg:mt-4">
                <h3 className="font-bold">{title}</h3>
                <p className="mt-1 max-w-sm text-sm text-pencil">{text}</p>
              </div>
            </li>
          );
        })}
      </ol>
    </section>
  );
}
