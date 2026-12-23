import {defineConfig} from '@playwright/test'
export default defineConfig({testDir:'./e2e',workers:1,timeout:45000,expect:{timeout:10000},use:{baseURL:process.env.E2E_URL||'http://localhost:5183',channel:process.env.CHROME_CHANNEL||undefined}})
