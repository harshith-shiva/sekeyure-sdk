/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        parchment: {
          50: "#FCFAF6",
          100: "#F9F7F1",
          200: "#F4F0E6",
          300: "#ECE5D8",
          400: "#DFD6C3",
          500: "#C8BC9F",
        },
        ink: {
          light: "#2C2D35",
          DEFAULT: "#18191D",
          deep: "#0F1012",
        },
        panel: {
          DEFAULT: "#18191D",
          dark: "#121316",
          light: "#23252B",
          border: "#2F323A",
        },
        hazard: {
          DEFAULT: "#E54D2E",
          hover: "#F76808",
          muted: "rgba(229, 77, 46, 0.15)",
        },
        verdict: {
          allow: "#10B981",
          stepup: "#F59E0B",
          deny: "#EF4444",
          skip: "#6B7280",
        },
      },
      fontFamily: {
        serif: ["Fraunces", "serif"],
        sans: ["'Plus Jakarta Sans'", "sans-serif"],
        mono: ["'JetBrains Mono'", "monospace"],
      },
      boxShadow: {
        instrument: "0 2px 8px -2px rgba(15, 16, 18, 0.08), 0 1px 2px rgba(15, 16, 18, 0.04)",
        panel: "0 10px 25px -5px rgba(0, 0, 0, 0.3), 0 8px 10px -6px rgba(0, 0, 0, 0.3)",
      },
    },
  },
  plugins: [],
};
