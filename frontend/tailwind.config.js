/** @type {import('tailwindcss').Config} */
export default {
    content: [
        "./index.html",
        "./src/**/*.{js,ts,jsx,tsx}",
    ],
    darkMode: 'class',
    theme: {
        extend: {
            colors: {
                bg: 'var(--color-background)',
                surface: 'var(--color-surface)',
                'surface-elevated': 'var(--color-surface-elevated)',
                fg: 'var(--color-text)',
                'fg-muted': 'var(--color-text-muted)',
                'on-accent': 'var(--color-text-on-accent)',
                primary: 'var(--color-accent)',
                'primary-hover': 'var(--color-accent-hover)',
                secondary: '#8b5cf6',
                border: 'var(--color-border)',
                success: 'var(--color-success)',
                warning: 'var(--color-warning)',
                danger: 'var(--color-danger)',
                info: 'var(--color-info)',
            },
        },
    },
    plugins: [],
}
