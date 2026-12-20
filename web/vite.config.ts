import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

interface ProxyRequestLike {
  setHeader(name: string, value: string): void;
}

interface ProxyEmitterLike {
  on(event: 'proxyReq', listener: (proxyReq: ProxyRequestLike) => void): void;
}

export default defineConfig({
  plugins: [react()],
  server: {
    host: '127.0.0.1',
    port: 5173,
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8765',
        changeOrigin: true,
        configure: (proxy) => {
          // The backend keeps its same-origin guard. The dev proxy rewrites the
          // browser's 5173 Origin/Host to the backend origin before forwarding.
          (proxy as unknown as ProxyEmitterLike).on('proxyReq', (proxyReq) => {
            proxyReq.setHeader('origin', 'http://127.0.0.1:8765');
          });
        },
      },
    },
  },
  build: {
    outDir: 'dist',
    emptyOutDir: true,
    sourcemap: false,
  },
});
