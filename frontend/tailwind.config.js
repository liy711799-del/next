/** @type {import('tailwindcss').Config} */
import typography from '@tailwindcss/typography'

export default {
  darkMode: ['class'],
  content: [
    './index.html',
    './src/**/*.{js,ts,jsx,tsx}',
  ],
  theme: {
    extend: {
      colors: {
        border: 'hsl(var(--border))',
        input: 'hsl(var(--input))',
        ring: 'hsl(var(--ring))',
        background: 'hsl(var(--background))',
        foreground: 'hsl(var(--foreground))',
        primary: {
          DEFAULT: 'hsl(var(--primary))',
          foreground: 'hsl(var(--primary-foreground))',
        },
        secondary: {
          DEFAULT: 'hsl(var(--secondary))',
          foreground: 'hsl(var(--secondary-foreground))',
        },
        muted: {
          DEFAULT: 'hsl(var(--muted))',
          foreground: 'hsl(var(--muted-foreground))',
        },
        accent: {
          DEFAULT: 'hsl(var(--accent))',
          foreground: 'hsl(var(--accent-foreground))',
        },
        card: {
          DEFAULT: 'hsl(var(--card))',
          foreground: 'hsl(var(--card-foreground))',
        },
      },
      borderRadius: {
        lg: 'var(--radius)',
        md: 'calc(var(--radius) - 2px)',
        sm: 'calc(var(--radius) - 4px)',
      },
      animation: {
        'spin-ultra-slow': 'spin 120s linear infinite',
        'spin-slow': 'spin 60s linear infinite',
        'spin-reverse-slow': 'spin-reverse 60s linear infinite',
      },
      keyframes: {
        'spin-reverse': {
          to: { transform: 'rotate(-360deg)' },
        },
        breathe: {
          '0%, 100%': { 
            boxShadow: '0 0 15px 0 hsl(var(--primary) / 0.05)',
            borderColor: 'hsl(var(--border) / 0.8)',
          },
          '50%': { 
            boxShadow: '0 0 35px 6px hsl(var(--primary) / 0.25)',
            borderColor: 'hsl(var(--primary) / 0.7)',
          },
        },
        'shine-pass': {
          '0%': { 
            boxShadow: '0 0 15px 0 hsl(var(--primary) / 0.05)',
            borderColor: 'hsl(var(--border) / 0.8)',
          },
          '40%': { 
            boxShadow: '0 0 15px 0 hsl(var(--primary) / 0.05)',
            borderColor: 'hsl(var(--border) / 0.8)',
          },
          '50%': { 
            boxShadow: '0 0 35px 6px hsl(var(--primary) / 0.25)',
            borderColor: 'hsl(var(--primary) / 0.7)',
          },
          '60%': { 
            boxShadow: '0 0 15px 0 hsl(var(--primary) / 0.05)',
            borderColor: 'hsl(var(--border) / 0.8)',
          },
          '100%': { 
            boxShadow: '0 0 15px 0 hsl(var(--primary) / 0.05)',
            borderColor: 'hsl(var(--border) / 0.8)',
          },
        }
      },
    },
  },
  plugins: [typography],
}

