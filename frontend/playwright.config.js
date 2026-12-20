import { defineConfig } from '@playwright/test'
export default defineConfig({
  testDir:'./tests', testMatch:['workflows.spec.js','study-web.spec.js','preferences-web.spec.js'], workers:1, timeout:30000,
  use:{baseURL:process.env.TEST_BASE_URL || 'http://127.0.0.1:5000',viewport:{width:1440,height:1000},trace:'retain-on-failure',screenshot:'only-on-failure'},
  outputDir:'test-results', reporter:[['list'],['json',{outputFile:'../artifacts/browser-tests.json'}]],
})
