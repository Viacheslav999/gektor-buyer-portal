import {defineConfig} from 'vitest/config'
import react from '@vitejs/plugin-react'
import tailwind from '@tailwindcss/vite'
const proxy={'/api/v1/auth':'http://127.0.0.1:8111','/api/v1/users':'http://127.0.0.1:8111','/api/v1/':'http://127.0.0.1:8112'}
export default defineConfig({plugins:[react(),tailwind()],base:'/',server:{port:5183,strictPort:true,proxy},preview:{port:5183,strictPort:true,proxy},test:{environment:'jsdom',include:['src/**/*.test.tsx']}})
