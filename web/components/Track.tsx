import { Check } from "lucide-react";
import type { Stage } from "@/lib/api";

// The flow really is a sequence, so it is drawn as one: four stops on a line, ticked when reached.
const STOPS = ["Found", "Researched", "Drafted", "Approved"] as const;
const REACHED: Record<Stage, number> = { found: 1, unusable: 1, researched: 2, drafted: 3, approved: 4 };

export function Track({ stage }: { stage: Stage }) {
  const reached = REACHED[stage];
  return (
    <ol className="flex items-start" aria-label={`Progress: ${STOPS[reached - 1]}`}>
      {STOPS.map((name, i) => {
        const done = i < reached;
        const last = i === STOPS.length - 1;
        const approved = name === "Approved" && done;
        const dot = approved
          ? "bg-stamp text-white"
          : done
            ? "bg-verdigris text-white"
            : "border-2 border-rule bg-sheet text-pencil";
        return (
          <li key={name} className="flex flex-1 flex-col items-start last:flex-none">
            <div className="flex w-full items-center">
              <span className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-xs font-bold ${dot}`}>
                {done ? <Check size={14} strokeWidth={3} aria-hidden /> : i + 1}
              </span>
              {!last && <span className={`mx-1 h-0.5 flex-1 rounded ${i < reached - 1 ? "bg-verdigris" : "bg-rule"}`} />}
            </div>
            <span className={`mt-1.5 text-[0.6875rem] sm:text-xs ${done ? "font-semibold text-ink" : "text-pencil"}`}>{name}</span>
          </li>
        );
      })}
    </ol>
  );
}
