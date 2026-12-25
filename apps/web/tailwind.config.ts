import type { Config } from 'tailwindcss';

const rgb = (name: string) => `rgb(var(--${name}) / <alpha-value>)`;

export default {
  darkMode: 'class',
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        canvas: rgb('canvas'),
        surface: {
          DEFAULT: rgb('surface'),
          subtle: rgb('surface-subtle'),
          raised: rgb('surface-raised'),
        },
        ink: {
          DEFAULT: rgb('ink'),
          soft: rgb('ink-soft'),
        },
        muted: rgb('muted'),
        line: {
          DEFAULT: rgb('line'),
          strong: rgb('line-strong'),
        },
        accent: {
          DEFAULT: rgb('accent'),
          strong: rgb('accent-strong'),
          soft: rgb('accent-soft'),
          fg: rgb('on-accent'),
        },
        success: { DEFAULT: rgb('success'), soft: rgb('success-soft') },
        warning: { DEFAULT: rgb('warning'), soft: rgb('warning-soft') },
        danger: { DEFAULT: rgb('danger'), soft: rgb('danger-soft'), fg: rgb('danger-fg') },
        info: { DEFAULT: rgb('info'), soft: rgb('info-soft') },
        violet: { DEFAULT: rgb('violet'), soft: rgb('violet-soft') },
        sidebar: {
          DEFAULT: rgb('sidebar-bg'),
          ink: rgb('sidebar-ink'),
          muted: rgb('sidebar-muted'),
          line: rgb('sidebar-line'),
          active: rgb('sidebar-active'),
          accent: rgb('sidebar-accent'),
        },
      },
      fontFamily: {
        sans: [
          'ui-sans-serif',
          'system-ui',
          '-apple-system',
          'BlinkMacSystemFont',
          '"Segoe UI"',
          'Roboto',
          '"Helvetica Neue"',
          'Arial',
          'sans-serif',
        ],
        serif: [
          '"Iowan Old Style"',
          '"Palatino Linotype"',
          'Palatino',
          '"Book Antiqua"',
          'Georgia',
          'serif',
        ],
        mono: [
          'ui-monospace',
          'SFMono-Regular',
          '"SF Mono"',
          'Menlo',
          'Consolas',
          '"Liberation Mono"',
          'monospace',
        ],
      },
      boxShadow: {
        card: '0 1px 2px rgb(9 20 18 / 0.04), 0 1px 1px rgb(9 20 18 / 0.03)',
        raised: '0 12px 32px -12px rgb(9 20 18 / 0.18), 0 2px 6px rgb(9 20 18 / 0.06)',
      },
      keyframes: {
        'fade-in': {
          from: { opacity: '0' },
          to: { opacity: '1' },
        },
        'rise-in': {
          from: { opacity: '0', transform: 'translateY(6px)' },
          to: { opacity: '1', transform: 'translateY(0)' },
        },
      },
      animation: {
        'fade-in': 'fade-in 160ms ease-out both',
        'rise-in': 'rise-in 200ms ease-out both',
      },
    },
  },
  plugins: [],
} satisfies Config;
