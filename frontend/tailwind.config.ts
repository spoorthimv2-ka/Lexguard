import type { Config } from "tailwindcss";

const config: Config = {
  content: [
    "./pages/**/*.{js,ts,jsx,tsx,mdx}",
    "./components/**/*.{js,ts,jsx,tsx,mdx}",
    "./app/**/*.{js,ts,jsx,tsx,mdx}",
    "./lib/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      colors: {
        obsidian: "#0A0B0F",
        slate: {
          900: "#111318",
          800: "#1A1D24",
          700: "#222530",
          600: "#2E3240",
          500: "#3D4255",
          400: "#5A607A",
          300: "#8890A8",
          200: "#B8BDD0",
          100: "#E2E5EF",
        },
        crimson: {
          DEFAULT: "#C41E3A",
          600: "#A01830",
          400: "#E0304F",
          200: "#F5C6CE",
          100: "#FDE8EB",
        },
        amber: {
          DEFAULT: "#F59E0B",
          600: "#D97706",
          400: "#FBBF24",
          100: "#FEF3C7",
        },
        emerald: {
          DEFAULT: "#10B981",
          600: "#059669",
          400: "#34D399",
          100: "#D1FAE5",
        },
      },
      fontFamily: {
        syne: ["var(--font-syne)", "sans-serif"],
        mono: ["var(--font-ibm-plex-mono)", "monospace"],
      },
      borderRadius: {
        sm: "2px",
        DEFAULT: "4px",
        md: "4px",
        lg: "4px",
        xl: "4px",
        "2xl": "4px",
        full: "4px",
      },
      animation: {
        shimmer: "shimmer 1.5s infinite",
        "fill-bar": "fill-bar 0.8s ease-out forwards",
        "fade-in": "fade-in 0.2s ease-out",
      },
      keyframes: {
        shimmer: {
          "0%": { backgroundPosition: "-400px 0" },
          "100%": { backgroundPosition: "400px 0" },
        },
        "fill-bar": {
          "0%": { width: "0%" },
          "100%": { width: "var(--bar-width)" },
        },
        "fade-in": {
          "0%": { opacity: "0", transform: "translateY(-4px)" },
          "100%": { opacity: "1", transform: "translateY(0)" },
        },
      },
    },
  },
  plugins: [],
};
export default config;
