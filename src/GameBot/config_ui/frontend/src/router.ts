import { createRouter, createWebHashHistory } from 'vue-router'
import PlanPage from './pages/PlanPage.vue'
import AccountPage from './pages/AccountPage.vue'
import RoutePage from './pages/RoutePage.vue'
import GuidePage from './pages/GuidePage.vue'
import SettingPage from './pages/SettingPage.vue'
import SidebarLabPage from './pages/SidebarLabPage.vue'

export default createRouter({
  history: createWebHashHistory(),
  routes: [
    { path: '/', redirect: '/plan' },
    { path: '/plan', name: 'plan', component: PlanPage },
    { path: '/account', name: 'account', component: AccountPage },
    { path: '/route', name: 'route', component: RoutePage },
    { path: '/guide', name: 'guide', component: GuidePage },
    { path: '/setting', name: 'setting', component: SettingPage },
    { path: '/sidebar-lab', name: 'sidebar-lab', component: SidebarLabPage }
  ]
})
