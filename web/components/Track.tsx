import type { Stage } from "@/lib/api";

// The flow really is a sequence, so it is drawn as one: four stops on a line.
const STOPS = ["Found", "Researched", "Drafted", "Approved"] as const;
const REACHED: Record<Stage, number> = { found: 1, unusable: 1, researched: 2, drafted: 3, approved: 4 };

export function Track({ stage }: { stage: Stage }) {
  const reached = REACHED[stage];
  return (
    <ol className="flex items-start" aria-label={`Progress: ${STOPS[reached - 1]}`}>
      {STOPS.map((name, i) => {
        const done = i < reached;
        const last = i === STOPS.length - 1;
        const color = name === "Approved" && done ? "bg-stamp border-stamp" : done ? "bg-verdigris border-verdigris" : "bg-sheet border-rule";
        return (
          <li key={name} className="relative flex flex-1 flex-col items-start last:flex-none">
            <div className="flex w-full items-center">
              <span className={`h-3 w-3 shrink-0 rounded-full border-2 ${color}`} />
              {!last && <span className={`h-0.5 flex-1 ${i < reached - 1 ? "bg-verdigris" : "bg-rule"}`} />}
            </div>
            <span className={`mt-1.5 text-[0.6875rem] sm:text-xs ${done ? "font-semibold text-ink" : "text-pencil"}`}>{name}</span>
          </li>
        );
      })}
    </ol>
  );
}

export const STAGE_LABEL: Record<Stage, string> = {
  found: "Found",
  researched: "Researched",
  unusable: "Site not usable",
  drafted: "Draft ready",
  approved: "Approved",
};

export const STAGE_DOT: Record<Stage, string> = {
  found: "border-2 border-rule",
  researched: "border-2 border-verdigris",
  unusable: "bg-amber",
  drafted: "bg-verdigris",
  approved: "bg-stamp",
};
