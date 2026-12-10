import type { Config } from "tailwindcss";

const config: Config = {
  darkMode: ["class"],
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        navy: {
          950: "#060B16",
          900: "#0B1222",
          850: "#101A30",
          800: "#15223D",
        },
        teal: {
          accent: "#14B8A6",
          muted: "#0D9488",
        },
        cyan: {
          accent: "#22D3EE",
        },
      },
      fontFamily: {
        sans: ["Inter", "system-ui", "-apple-system", "sans-serif"],
        mono: ["JetBrains Mono", "ui-monospace", "SFMono-Regular", "monospace"],
      },
      boxShadow: {
        glass: "0 8px 32px rgba(2, 6, 23, 0.45)",
      },
    },
  },
  plugins: [],
};

export default config;
