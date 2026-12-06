// 菜单注册表：布局组件按本表渲染一级图标轨与二级面板，新增模块/子项只需登记数据
import type { Component } from 'vue'
import {
  GridOutline,
  PeopleOutline,
  NavigateOutline,
  HelpCircleOutline,
  SettingsOutline
} from '@vicons/ionicons5'

export interface MenuModule {
  key: string          // 与路由 name 一一对应
  title: string        // 悬浮提示与二级面板标题
  icon: Component
  // 二级面板数据源类型：'plans' = 任务方案列表面板；null = 无子项，点击图标直接导航
  panel: 'plans' | null
}

export const menuModules: MenuModule[] = [
  { key: 'plan', title: '玩家任务', icon: GridOutline, panel: 'plans' },
  { key: 'account', title: '账号管理', icon: PeopleOutline, panel: null },
  { key: 'route', title: '路线', icon: NavigateOutline, panel: null },
  { key: 'guide', title: '使用说明', icon: HelpCircleOutline, panel: null },
  { key: 'setting', title: '系统设置', icon: SettingsOutline, panel: null }
]
