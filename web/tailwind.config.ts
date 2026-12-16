import type { Config } from "tailwindcss";

// The design tokens, in one place. Named after the letter-writing desk they come from.
export default {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        paper: "#EEF1F4", // a cool grey for hover rows and chips inside cards
        grid: "#E6EDF4", // the notebook squares behind the page: pale blue, barely there
        sheet: "#FFFFFF", // the letter itself, and every card
        rule: "#D3DAE3", // hairlines between rows
        ink: "#18233D", // fountain-pen navy: all main text
        pencil: "#697386", // secondary text
        verdigris: { DEFAULT: "#0E6B66", soft: "#E1EFED" }, // actions, passed checks, "draft ready"
        stamp: { DEFAULT: "#5B3E96", soft: "#EEE9F6" }, // approved, and only approved
        amber: { DEFAULT: "#9A5B0B", soft: "#F6ECDA" }, // failed checks, warnings
        sky: { DEFAULT: "#2C5A8C", soft: "#E4EDF7" }, // clients, links to other companies, "researched"
        clay: { DEFAULT: "#8A4B2F", soft: "#F5E8E1" }, // a fourth badge tint, so neighbouring badges differ
      },
      fontFamily: {
        sans: ["var(--font-grotesk)", "system-ui", "sans-serif"],
        letter: ["var(--font-letter)", "Georgia", "serif"],
      },
      fontSize: {
        // A modular scale (ratio ~1.25) from a 15 px base.
        xs: ["0.8125rem", "1.25rem"],
        sm: ["0.875rem", "1.35rem"],
        base: ["0.9375rem", "1.5rem"],
        lg: ["1.0625rem", "1.6rem"],
        xl: ["1.3125rem", "1.75rem"],
        "2xl": ["1.6875rem", "2.1rem"],
        "3xl": ["2.125rem", "2.5rem"],
        "4xl": ["2.75rem", "3.1rem"],
      },
      boxShadow: {
        sheet: "0 1px 0 #D3DAE3, 0 10px 30px -18px rgba(24,35,61,0.35)",
        card: "0 1px 0 #D3DAE3",
      },
    },
  },
  plugins: [],
} satisfies Config;
