import { createApp } from 'vue'
import App from './App.vue'
import router from './router'

// Bootstrap 5 样式（JS 交互组件按需在后引入，仅用 CSS 已覆盖当前需求）
import 'bootstrap/dist/css/bootstrap.min.css'
import './assets/main.css'
import './assets/personal.css'
import './assets/glass.css'
import './assets/appearance.css'
import './assets/glass-minimal.css'
import './assets/study-fit.css'
import { setupAppearance } from './stores/appearance'
import { setupMobile } from './personal/mobile'

setupAppearance()
createApp(App).use(router).mount('#app')
setupMobile(router)
