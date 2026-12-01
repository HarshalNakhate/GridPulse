/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx,ts,tsx}'],
  theme: {
    extend: {
      colors: {
        telemetry: {
          bg: '#141414',
          surface: '#222225',
          surfaceAlt: '#262629',
          border: '#333338',
          grid: '#2E2E32',
          text: '#F4F4F5',
          muted: '#9CA3AF',
          safe: '#7CB342',
          caution: '#FBC02D',
          breach: '#E53935',
          teal: '#38BDF8',
          mint: '#2DD4BF',
        },
      },
      fontFamily: {
        sans: ['Inter', 'system-ui', '-apple-system', 'Segoe UI', 'Roboto', 'sans-serif'],
        mono: ['JetBrains Mono', 'ui-monospace', 'SFMono-Regular', 'Menlo', 'monospace'],
      },
    },
  },
  plugins: [],
}
