/** @type {import('tailwindcss').Config} */
import { type } from 'tailwindcss'

export default {
  content: [
    './index.html',
    './src/**/*.{js,ts,jsx,tsx}',
  ],
  theme: {
    extend: {
      colors: {
        wellnest: {
          primaryLavender: '#B9A4E8',
          deepPurple: '#967BC6',
          backgroundCream: '#FFF9F1',
          surfaceWhite: '#FFFFFF',
          blushPink: '#F5DCE8',
          softSage: '#C8DDCE',
          primaryText: '#302B3A',
          secondaryText: '#777180',
        },
      },
      fontFamily: {
        primary: ['Plus Jakarta Sans', 'sans-serif'],
        secondary: ['Inter', 'sans-serif'],
      },
    },
  },
  plugins: [],
}