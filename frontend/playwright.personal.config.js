import { defineConfig } from '@playwright/test'
export default defineConfig({testDir:'./tests',testMatch:['personal-ui.spec.js','study-ui.spec.js','preferences-ui.spec.js'],workers:1,timeout:30000,
  use:{baseURL:'http://127.0.0.1:5174',viewport:{width:390,height:844},isMobile:true,hasTouch:true,trace:'retain-on-failure',screenshot:'only-on-failure'},
  outputDir:'test-results-personal',reporter:[['list'],['json',{outputFile:'../artifacts/personal-browser-tests.json'}]],
})
