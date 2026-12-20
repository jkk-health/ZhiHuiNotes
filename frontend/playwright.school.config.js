import { defineConfig } from '@playwright/test'
export default defineConfig({
  testDir: './tests', testMatch: ['school-import.spec.js', 'study-ui.spec.js'], workers: 1, timeout: 30000,
  use: { baseURL: 'http://127.0.0.1:18774', viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true, screenshot: 'only-on-failure', trace: 'retain-on-failure' },
  outputDir: 'test-results-personal',
  reporter: [['list'], ['json', { outputFile: '../artifacts/school-import-browser-tests.json' }]],
})
