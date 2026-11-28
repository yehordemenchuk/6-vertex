import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// Dev proxy: API paths -> backend. The API key never reaches the browser.
const backend = process.env.BACKEND_URL ?? 'http://localhost:8000';

export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      '/ask': backend,
      '/chat': backend,
      '/session': backend,
      '/community': backend,
      '/staff-card': backend,
      '/timeline': backend,
    },
  },
});
