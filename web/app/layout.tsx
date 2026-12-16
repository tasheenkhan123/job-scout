import type { Metadata } from "next";
import { Literata, Schibsted_Grotesk } from "next/font/google";
import Link from "next/link";
import { DEMO } from "@/lib/demo";
import "./globals.css";

// next/font downloads the fonts once and serves them from this app (no request to Google from the
// browser, no layout jump while they load). Two clearly different faces: one for the tool, one for the letter.
const grotesk = Schibsted_Grotesk({ subsets: ["latin"], variable: "--font-grotesk" });
const letter = Literata({ subsets: ["latin"], variable: "--font-letter" });

export const metadata: Metadata = {
  title: "Job Scout",
  description: "Find small companies, research them, and write an email you review yourself.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`${grotesk.variable} ${letter.variable}`}>
      <body className="min-h-screen">
        {/* Letterhead: the city-tile mark (a square of street map with one pin: a small company in your city),
            the name, and one line on what it does,
            centred over a hairline like the top of a sheet of writing paper. */}
        <header className="mx-auto max-w-6xl px-5 sm:px-8">
          <div className="py-6 text-center">
            <Link href="/" className="inline-flex items-center gap-2.5 text-2xl font-extrabold tracking-tight sm:text-3xl">
              <CityTile />
              <span>
                Job <span className="text-verdigris">Scout</span>
              </span>
            </Link>
            <p className="mt-1.5 text-sm text-pencil">Find small companies. Learn what they do. Write to them yourself.</p>
            {DEMO && (
              <p className="mt-3 inline-block rounded-full bg-verdigris-soft px-3 py-1 text-xs font-semibold text-verdigris">
                Read-only demo with saved data: searching and writing need the local app.
              </p>
            )}
          </div>
        </header>
        <main className="mx-auto max-w-6xl px-5 pb-16 sm:px-8">{children}</main>
      </body>
    </html>
  );
}

/** The logo: a green tile of street map (blocks and one diagonal road) with a single pin. Drawn as SVG so it
 *  stays sharp at any size and needs no image file. */
function CityTile() {
  return (
    <svg viewBox="0 0 34 34" aria-hidden className="h-9 w-9 sm:h-10 sm:w-10">
      <rect x="1" y="1" width="32" height="32" rx="8" className="fill-verdigris" />
      <path d="M1 12 H33 M1 23 H33 M11 1 V33 M23 1 V33 M1 31 L31 1" stroke="#fff" strokeWidth="1.4" opacity="0.35" />
      <circle cx="23" cy="12" r="5" fill="#fff" />
      <circle cx="23" cy="12" r="2.2" className="fill-verdigris" />
    </svg>
  );
}
