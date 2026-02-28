/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{vue,js,ts,jsx,tsx}'],
  theme: {
    extend: {
      fontFamily: {
        sans: ['"SF Pro Display"', '"PingFang SC"', 'system-ui', 'sans-serif'],
      },
      colors: {
        nyc: {
          card: '#18181B',
          border: '#27272A',
          accent: '#22D3EE',
          soft: '#A1A1AA',
        },
      },
      boxShadow: {
        glow: '0 10px 40px rgba(34, 211, 238, 0.18)',
      },
    },
  },
  plugins: [],
}
