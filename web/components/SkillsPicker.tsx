"use client";

import { ChevronDown, X } from "lucide-react";
import { useEffect, useId, useRef, useState } from "react";
import type { Skill } from "@/lib/api";

/**
 * A multi-select built by hand (no package): a DISCLOSURE button (aria-expanded says open or shut) that shows
 * a panel of real checkboxes. Real checkboxes = Space toggles, Tab moves, and screen readers say "checked"
 * for free. Escape or a click outside closes it. Picked skills show as small tags you can remove.
 * The tags sit NEXT TO the button, not inside it: a button inside a button is invalid HTML.
 */
export function SkillsPicker({ options, value, onChange }: { options: Skill[]; value: string[]; onChange: (v: string[]) => void }) {
  const [open, setOpen] = useState(false);
  const wrap = useRef<HTMLDivElement>(null);
  const button = useRef<HTMLButtonElement>(null);
  const panelId = useId();
  const label = (slug: string) => options.find((o) => o.slug === slug)?.label ?? slug;

  useEffect(() => {
    if (!open) return;
    const outside = (e: PointerEvent) => {
      if (!wrap.current?.contains(e.target as Node)) setOpen(false);
    };
    const escape = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setOpen(false);
        button.current?.focus(); // give focus back to where it came from, or a keyboard user is lost
      }
    };
    document.addEventListener("pointerdown", outside);
    document.addEventListener("keydown", escape);
    return () => {
      document.removeEventListener("pointerdown", outside);
      document.removeEventListener("keydown", escape);
    };
  }, [open]);

  const toggle = (slug: string) => onChange(value.includes(slug) ? value.filter((s) => s !== slug) : [...value, slug]);

  return (
    <div ref={wrap} className="relative">
      <span id={`${panelId}-label`} className="mb-1.5 block text-sm font-semibold">
        Skills
      </span>
      <div
        className={`flex min-h-[3.125rem] w-full flex-wrap items-center gap-1.5 rounded-lg border bg-sheet py-1.5 pl-2 pr-1.5 transition-colors ${
          open ? "border-verdigris ring-2 ring-verdigris/20" : "border-rule hover:border-pencil"
        }`}
      >
        {value.map((slug) => (
          <span key={slug} className="inline-flex items-center gap-0.5 rounded-full bg-verdigris-soft py-0.5 pl-2.5 pr-1 text-xs font-semibold text-verdigris">
            {label(slug)}
            <button
              type="button"
              onClick={() => toggle(slug)}
              aria-label={`Remove ${label(slug)}`}
              className="rounded-full p-0.5 hover:bg-verdigris/15"
            >
              <X size={12} strokeWidth={2.5} aria-hidden />
            </button>
          </span>
        ))}
        <button
          ref={button}
          type="button"
          aria-expanded={open}
          aria-controls={panelId}
          aria-labelledby={`${panelId}-label ${panelId}-btn`}
          id={`${panelId}-btn`}
          onClick={() => setOpen((o) => !o)}
          className="flex min-w-[8rem] flex-1 items-center justify-between gap-2 rounded-md px-2 py-1.5 text-left text-base text-pencil outline-none focus-visible:ring-2 focus-visible:ring-verdigris/30"
        >
          {value.length ? "Add skills" : "Select skills"}
          <ChevronDown size={18} aria-hidden className={`shrink-0 transition-transform ${open ? "rotate-180" : ""}`} />
        </button>
      </div>

      {open && (
        <div id={panelId} className="absolute left-0 right-0 z-20 mt-1.5 rounded-lg border border-rule bg-sheet p-2 shadow-sheet">
          <fieldset>
            <legend className="sr-only">Skills</legend>
            <div className="grid max-h-72 grid-cols-1 gap-0.5 overflow-y-auto sm:grid-cols-2">
              {options.map((o) => (
                <label key={o.slug} className="flex cursor-pointer items-center gap-2.5 rounded-md px-2.5 py-2 text-sm hover:bg-paper">
                  <input
                    type="checkbox"
                    checked={value.includes(o.slug)}
                    onChange={() => toggle(o.slug)}
                    className="h-4 w-4 shrink-0 accent-verdigris"
                  />
                  <span className="min-w-0 flex-1 truncate">{o.label}</span>
                  {o.count != null && (
                    <span className="text-xs tabular-nums text-pencil" aria-label={`${o.count} companies`}>
                      {o.count}
                    </span>
                  )}
                </label>
              ))}
            </div>
          </fieldset>
          <div className="mt-1 flex items-center justify-between gap-3 border-t border-rule px-2.5 pt-2 text-xs text-pencil">
            <span>Skills your saved companies mention; the number is how many. “Vibe coding” is under AI / LLM apps.</span>
            {value.length > 0 && (
              <button type="button" onClick={() => onChange([])} className="font-semibold text-verdigris hover:underline">
                Clear
              </button>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
