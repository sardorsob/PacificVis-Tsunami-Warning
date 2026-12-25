import {defineConfig} from "vite";
import react from "@vitejs/plugin-react";
export default defineConfig({plugins:[react()],publicDir:false,build:{outDir:"../../package/public",emptyOutDir:false,assetsDir:"",sourcemap:false,rollupOptions:{input:"demos.html"}}});
