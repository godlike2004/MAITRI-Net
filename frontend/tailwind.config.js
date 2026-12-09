/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      colors: {
        space: { 950: '#030712', 900: '#050b1a', 800: '#0a1428', 700: '#10203d', 600: '#1a2f55' },
        aura: { cyan: '#22d3ee', blue: '#3b82f6', green: '#34d399', yellow: '#fbbf24', red: '#f87171' },
      },
      fontFamily: {
        sans: ['Inter', 'ui-sans-serif', 'system-ui', 'Segoe UI', 'sans-serif'],
        mono: ['JetBrains Mono', 'ui-monospace', 'Consolas', 'monospace'],
      },
      boxShadow: { glow: '0 0 24px rgba(34,211,238,0.15)' },
    },
  },
  plugins: [],
}
