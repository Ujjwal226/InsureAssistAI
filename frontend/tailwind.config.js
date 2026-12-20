/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        charcoal: "var(--color-charcoal)",
        sand: "var(--color-sand)",
        electric: {
          DEFAULT: "var(--color-electric-blue)",
          hover: "var(--color-electric-blue-hover)",
          soft: "var(--color-electric-blue-soft)",
        },
        workspace: "var(--bg-workspace)",
        surface: "var(--bg-surface)",
        ink: {
          DEFAULT: "var(--text-primary)",
          secondary: "var(--text-secondary)",
        },
        line: "var(--border-subtle)",
        status: {
          success: "var(--color-success)",
          "success-bg": "var(--color-success-bg)",
          warning: "var(--color-warning)",
          "warning-bg": "var(--color-warning-bg)",
          error: "var(--color-error)",
          "error-bg": "var(--color-error-bg)",
          info: "var(--color-info)",
          "info-bg": "var(--color-info-bg)",
        },
      },
      fontFamily: {
        sans: ["Inter", "system-ui", "-apple-system", "BlinkMacSystemFont", "Segoe UI", "sans-serif"],
      },
      boxShadow: {
        card: "var(--shadow-card)",
        elevated: "var(--shadow-elevated)",
      },
      borderRadius: {
        card: "var(--radius-card)",
      },
    },
  },
  plugins: [],
};
