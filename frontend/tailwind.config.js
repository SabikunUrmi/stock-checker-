/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        brand: { 50: "#effaf6", 100: "#d7f3e8", 200: "#b1e6d3", 300: "#7fd2b7", 400: "#4ab89a", 500: "#2a9d80", 600: "#1d7f69", 700: "#1a6656", 800: "#175245", 900: "#144339" },
        ink: { 50: "#f7f8fa", 100: "#eef0f4", 200: "#dde1e8", 300: "#c3c9d4", 400: "#98a1b1", 500: "#6b7587", 600: "#515a6b", 700: "#3d4554", 800: "#272d3a", 900: "#161a23" },
      },
      fontFamily: { sans: ['"Inter"', "ui-sans-serif", "system-ui", "-apple-system", '"Segoe UI"', "Roboto", "sans-serif"] },
      boxShadow: { card: "0 1px 2px rgba(22,26,35,.05), 0 1px 3px rgba(22,26,35,.06)" },
    },
  },
  plugins: [],
};
