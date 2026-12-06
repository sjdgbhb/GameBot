import { boot } from './store/boot'
import { api } from './api'

// 异步引导：真实后端数据先于应用模块图就绪。
// 动态 import 延迟 App/store/router 求值到数据到达之后——store 模块级派生常量依赖快照。
async function start() {
  const [snapshot, profiles, accounts, processes] = await Promise.all([
    api.snapshot(), api.profiles(), api.accounts(), api.processes()
  ])
  boot.snapshot = snapshot
  boot.profiles = profiles
  boot.accounts = accounts
  boot.processes = processes
  if (profiles.length) {
    boot.firstPlanview = await api.planview(profiles[0].id).catch(() => null)
  }
  await import('./main-app')
}

start().catch(e => {
  document.body.innerHTML = '<div style="color:#e06a8a;font:14px monospace;padding:40px">配置器后端连接失败：' + e.message + '<br>请确认服务已启动（python -m GameBot.config_ui.server）</div>'
})
