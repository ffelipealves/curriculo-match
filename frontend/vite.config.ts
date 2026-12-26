import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    port: 5173,
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
      '/static': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
      '/runs': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
        bypass(req) {
          // Navegação HTML do browser fica no SPA; preview/pdf/cover-letter vão ao FastAPI
          const url = req.url || '';
          if (
            url.endsWith('/preview') ||
            url.includes('/preview?') ||
            url.endsWith('/pdf') ||
            url.endsWith('/cover-letter') ||
            url.endsWith('/cover-letter/pdf')
          ) {
            return undefined;
          }
          if (req.headers.accept && req.headers.accept.includes('text/html')) {
            return '/index.html';
          }
          return undefined;
        },
      },
    },
  },
  build: {
    outDir: 'dist',
    emptyOutDir: true,
  },
});
