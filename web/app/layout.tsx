import type { Metadata } from "next";
import { Literata, Schibsted_Grotesk } from "next/font/google";
import Link from "next/link";
import { Compass } from "lucide-react";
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
        {/* Letterhead: a small compass mark (a scout finds the way), the name, and one line on what it does,
            centred over a hairline like the top of a sheet of writing paper. */}
        <header className="mx-auto max-w-6xl px-5 sm:px-8">
          <div className="border-b border-rule py-6 text-center">
            <Link href="/" className="inline-flex items-center gap-2.5 text-2xl font-extrabold tracking-tight sm:text-3xl">
              <span aria-hidden className="flex h-9 w-9 items-center justify-center rounded-full bg-verdigris text-white shadow-card sm:h-10 sm:w-10">
                <Compass size={20} strokeWidth={2.25} />
              </span>
              <span>
                Job <span className="text-verdigris">Scout</span>
              </span>
            </Link>
            <p className="mt-1.5 text-sm text-pencil">Find small companies. Learn what they do. Write to them yourself.</p>
          </div>
        </header>
        <main className="mx-auto max-w-6xl px-5 pb-16 sm:px-8">{children}</main>
      </body>
    </html>
  );
}
