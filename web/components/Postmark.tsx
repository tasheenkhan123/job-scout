/** The approval postmark: violet stamp-pad ink, slightly rough edges (an SVG noise filter), tilted.
 *  It only animates when she has just approved (not every time the page opens). */
export function Postmark({ date, land }: { date: string; land: boolean }) {
  const day = new Date(date).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
  return (
    <svg
      viewBox="0 0 160 160"
      role="img"
      aria-label={`Approved on ${day}`}
      className={`pointer-events-none h-24 w-24 text-stamp sm:h-32 sm:w-32 ${land ? "stamp-land" : ""}`}
      style={{ transform: "rotate(-8deg)" }}
    >
      <defs>
        <filter id="ink">
          <feTurbulence type="fractalNoise" baseFrequency="0.8" numOctaves="2" seed="7" result="noise" />
          <feDisplacementMap in="SourceGraphic" in2="noise" scale="2.2" />
        </filter>
        <path id="ring" d="M80,80 m-60,0 a60,60 0 1,1 120,0 a60,60 0 1,1 -120,0" />
      </defs>
      <g filter="url(#ink)" opacity="0.88">
        <circle cx="80" cy="80" r="75" fill="none" stroke="currentColor" strokeWidth="3.5" />
        <circle cx="80" cy="80" r="47" fill="none" stroke="currentColor" strokeWidth="1.5" />
        <text fill="currentColor" fontSize="12.5" fontWeight="700" letterSpacing="2.4">
          <textPath href="#ring">Job Scout ✶ read and approved by you ✶</textPath>
        </text>
        <text x="80" y="79" textAnchor="middle" fill="currentColor" fontSize="18" fontWeight="800">
          Approved
        </text>
        <text x="80" y="98" textAnchor="middle" fill="currentColor" fontSize="11" fontWeight="600">
          {day}
        </text>
      </g>
    </svg>
  );
}
