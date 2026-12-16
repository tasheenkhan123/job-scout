import type { Metadata } from "next";
import { Literata, Schibsted_Grotesk } from "next/font/google";
import Link from "next/link";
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
        {/* The name, centred. The "nothing is ever sent" promise lives on the Email screen, where it matters. */}
        <div aria-hidden className="airmail h-1.5" />
        {/* Letterhead: the name centred over a hairline, like the top of a sheet of writing paper. */}
        <header className="mx-auto max-w-6xl px-5 sm:px-8">
          <div className="border-b border-rule py-6 text-center">
            <Link href="/" className="text-2xl font-extrabold tracking-tight sm:text-3xl">
              Job <span className="text-verdigris">Scout</span>
            </Link>
          </div>
        </header>
        <main className="mx-auto max-w-6xl px-5 pb-16 sm:px-8">{children}</main>
      </body>
    </html>
  );
}
