import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  base: "./",
  cacheDir: ".vite_cache",
  plugins: [react()],
  server: { port: 5340, strictPort: true },
  // RainbowKit pulls in @reown/appkit-ui, which ships truncated .js.map files that
  // crash esbuild's dep pre-bundler in dev. We don't need dep source maps in dev.
  optimizeDeps: {
    esbuildOptions: {
      sourcemap: false,
    },
  },
});
