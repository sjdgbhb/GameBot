import { createApp } from 'vue'
import { createPinia } from 'pinia'
import App from './App.vue'
import router from './router'
import { useMockStore } from './store/mock'
import './styles.css'

const app = createApp(App)
const pinia = createPinia()
app.use(pinia)
// 挂载前用预取数据初始化首屏方案草稿（无闪烁）
useMockStore().bootInit()
app.use(router)
app.mount('#app')
