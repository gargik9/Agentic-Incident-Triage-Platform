import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  server: {
    strictPort: true,
    // Bind mounts under WSL2/Docker don't always emit inotify events reliably;
    // polling keeps HMR working inside the container.
    watch: { usePolling: true },
  },
});
