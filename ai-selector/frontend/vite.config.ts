import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// 모듈만 단독으로 확인하는 화면용 설정이다.
export default defineConfig({
  root: "demo",
  plugins: [react()],
  server: { port: 5185, strictPort: true, proxy: { "/api": "http://127.0.0.1:8020" } },
});
