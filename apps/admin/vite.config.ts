import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// Vite 配置：
// - server.port：开发服务器端口。
// - server.proxy：把 /api 开头的请求转发到本机 FastAPI，
//   这样浏览器看到的是同源请求，开发阶段不用反复调跨域配置。
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      '/api': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
    },
  },
});
