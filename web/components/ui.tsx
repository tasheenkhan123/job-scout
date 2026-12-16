import Link from "next/link";
import { AlertTriangle, BadgeCheck, ChevronRight, FileSearch, Mail, Search, type LucideIcon } from "lucide-react";
import type { Stage } from "@/lib/api";

// Small building blocks shared by every screen. Server-safe (no state), so any page can use them.

const TINTS = [
  "bg-verdigris-soft text-verdigris",
  "bg-sky-soft text-sky", // no stamp violet here: violet means "approved" and nothing else
  "bg-amber-soft text-amber",
  "bg-clay-soft text-clay",
];

/** "Codemancers" -> "CO", "Nilenso Software" -> "NS". The colour comes from the name, so a company
 *  always gets the same colour, on every screen, without storing anything. */
export function Avatar({ name, size = "md" }: { name: string; size?: "md" | "lg" }) {
  const words = name.replace(/[^\p{L}\p{N} ]/gu, "").split(/\s+/).filter(Boolean);
  const initials = (words.length > 1 ? words[0][0] + words[1][0] : (words[0] ?? "?").slice(0, 2)).toUpperCase();
  let hash = 0;
  for (const ch of name) hash = (hash * 31 + ch.charCodeAt(0)) >>> 0;
  const dims = size === "lg" ? "h-14 w-14 rounded-xl text-lg" : "h-10 w-10 rounded-lg text-sm";
  return (
    <span aria-hidden className={`flex shrink-0 items-center justify-center font-bold ${dims} ${TINTS[hash % TINTS.length]}`}>
      {initials}
    </span>
  );
}

export function Pill({ children, tone = "gray", icon: Icon }: { children: React.ReactNode; tone?: Tone; icon?: LucideIcon }) {
  return (
    <span className={`inline-flex items-center gap-1 whitespace-nowrap rounded-full px-2.5 py-0.5 text-xs font-semibold ${TONE[tone]}`}>
      {Icon && <Icon size={13} strokeWidth={2.25} aria-hidden />}
      {children}
    </span>
  );
}

type Tone = "gray" | "verdigris" | "sky" | "stamp" | "amber";
const TONE: Record<Tone, string> = {
  gray: "bg-paper text-pencil",
  verdigris: "bg-verdigris-soft text-verdigris",
  sky: "bg-sky-soft text-sky",
  stamp: "bg-stamp-soft text-stamp",
  amber: "bg-amber-soft text-amber",
};

export const STAGE: Record<Stage, { label: string; tone: Tone; icon: LucideIcon }> = {
  found: { label: "Found", tone: "gray", icon: Search },
  unusable: { label: "Site not usable", tone: "amber", icon: AlertTriangle },
  researched: { label: "Researched", tone: "sky", icon: FileSearch },
  drafted: { label: "Draft ready", tone: "verdigris", icon: Mail },
  approved: { label: "Approved", tone: "stamp", icon: BadgeCheck },
};

export function StagePill({ stage }: { stage: Stage }) {
  const s = STAGE[stage];
  return (
    <Pill tone={s.tone} icon={s.icon}>
      {s.label}
    </Pill>
  );
}

const FIT_MAX = 0.6; // raw scores sit between ~0.1 and ~0.55; 0.45+ is a strong match

/** The raw fit (a cosine similarity, e.g. 0.48) as a match percentage: how close it is to the best score we
 *  ever see (0.6). So 0.48 -> 80%. It's a ranking aid, not "80% chance they hire you". */
export function matchPercent(fit: number) {
  return Math.round(Math.min(fit / FIT_MAX, 1) * 100);
}

/** "mid" -> "Medium company". Unknown size returns null, so nothing is shown. */
export function sizeLabel(size: string | null | undefined) {
  const names: Record<string, string> = { small: "Small company", mid: "Medium company", large: "Large company" };
  return size ? names[size] ?? null : null;
}

export function FitBar({ fit, matched }: { fit: number | null; matched?: string }) {
  if (fit === null) return <span className="text-xs text-pencil">no score</span>;
  return (
    <span className="flex flex-col items-end gap-1" title={matched ? `Closest match: ${matched}` : undefined}>
      <span className="text-sm font-bold tabular-nums">{matchPercent(fit)}%</span>
      <span className="h-1.5 w-16 rounded-full bg-rule">
        <span className="block h-1.5 rounded-full bg-verdigris" style={{ width: `${Math.min(fit / FIT_MAX, 1) * 100}%` }} />
      </span>
    </span>
  );
}

/** The step trail on top of every screen: Search › Companies › Searce › Email. The last step is where you are. */
export function Trail({ steps }: { steps: { label: string; href?: string }[] }) {
  return (
    <nav aria-label="Steps" className="flex flex-wrap items-center gap-1 text-sm text-pencil">
      {steps.map((s, i) => (
        <span key={s.label} className="flex items-center gap-1">
          {i > 0 && <ChevronRight size={14} aria-hidden className="text-rule" />}
          {s.href ? (
            <Link href={s.href} className="rounded px-1 hover:bg-sheet hover:text-ink">
              {s.label}
            </Link>
          ) : (
            <span aria-current="page" className="px-1 font-semibold text-ink">
              {s.label}
            </span>
          )}
        </span>
      ))}
    </nav>
  );
}

/** /companies?city=bengaluru&industry=software&skills=python,react (skills left out when none are picked). */
export const companiesHref = (city: string, industry: string, skills: string[] = []) =>
  `/companies?${new URLSearchParams({ city, industry, ...(skills.length ? { skills: skills.join(",") } : {}) })}`;

// Plain helpers live here, not in a "use client" file, so server components can call them too.
/** "ai" -> "AI", "new delhi" -> "New Delhi": 2-letter words are acronyms, the rest get a capital first letter. */
export function nice(x: string) {
  return x
    .split(" ")
    .map((w) => SPELLING[w] ?? (w.length <= 2 ? w.toUpperCase() : w.charAt(0).toUpperCase() + w.slice(1)))
    .join(" ");
}

/** Words with their own capitals, which the rule above would get wrong ("Saas"). */
const SPELLING: Record<string, string> = { saas: "SaaS" };

/** A word inside a sentence: lowercase as typed, except words with their own capitals ("small SaaS companies"). */
export function inSentence(x: string) {
  return x
    .split(" ")
    .map((w) => SPELLING[w] ?? (w === "ai" ? "AI" : w))
    .join(" ");
}
