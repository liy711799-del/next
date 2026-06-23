import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'
import path from 'path'

// https://vitejs.dev/config/
export default defineConfig(({ mode }) => {
  // Load env file based on `mode` in the current working directory.
  // Set the third parameter to '' to load all env regardless of the `VITE_` prefix.
  const env = loadEnv(mode, process.cwd(), '')

  // /api 默认走 ATOMS backend（:8001）；可观测性接口单独走 trace-platform（:8080）
  const apiTarget = process.env.VITE_API_TARGET || env.VITE_API_TARGET || 'http://localhost:8001'
  const observabilityTarget =
    process.env.VITE_OBSERVABILITY_TARGET || env.VITE_OBSERVABILITY_TARGET || 'http://localhost:8080'

  console.log(`[Vite] Proxying /api to: ${apiTarget}`)
  console.log(`[Vite] Proxying /api/analytics|trace|errors to: ${observabilityTarget}`)

  return {
    plugins: [react()],
    resolve: {
      alias: {
        '@': path.resolve(__dirname, './src'),
      },
    },
    server: {
      port: 5173,
      proxy: {
        // 顺序敏感：更具体的路径须写在 /api 之前
        '/api/analytics': {
          target: observabilityTarget,
          changeOrigin: true,
        },
        '/api/trace': {
          target: observabilityTarget,
          changeOrigin: true,
        },
        '/api/errors': {
          target: observabilityTarget,
          changeOrigin: true,
        },
        '/api': {
          target: apiTarget,
          changeOrigin: true,
        },
      },
    },
  }
})
