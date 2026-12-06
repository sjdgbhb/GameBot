<template>
  <aside
    class="sidebar-dual"
    @mouseenter="hovering = true"
    @mouseleave="hovering = false"
  >
    <!-- 一级图标轨：图标+文字标签（pure-admin 风），常驻，不随任务数量膨胀 -->
    <div class="rail">
      <div class="rail-brand" title="GameBot 控制台 · 九种兵器2">G</div>
      <div
        v-for="m in menuModules"
        :key="m.key"
        class="rail-item"
        :class="{ active: currentModule === m.key }"
        @click="goModule(m)"
      >
        <n-icon :size="19"><component :is="m.icon" /></n-icon>
        <span class="rail-label">{{ m.title }}</span>
      </div>
    </div>

    <!-- 二级面板：折叠态收缩为 54px 窄条（内容裁切露首字，pure-admin 式），无子项模块下隐藏 -->
    <div v-show="activeModule?.panel" class="panel" :class="{ collapsed }">
      <div class="panel-inner">
        <div class="panel-head">
          <span class="panel-title">{{ activeModule?.title }}</span>
        </div>
        <PlanPanel v-if="activeModule?.panel === 'plans'" />
      </div>
    </div>

    <!-- pure-admin 双控件：骑缝悬浮钮（hover/折叠态可见） + 轨底全宽条 -->
    <div
      v-if="activeModule?.panel && (hovering || collapsed)"
      class="center-collapse"
      :class="{ 'is-collapsed': collapsed }"
      :title="collapsed ? '展开面板' : '收起面板'"
      @click="setCollapsed(!collapsed)"
    >
      <svg viewBox="0 0 24 24" width="14" height="14" :style="{ transform: collapsed ? 'rotateY(180deg)' : 'none' }">
        <path fill="currentColor" :d="ARROW_LEFT_DOUBLE" />
      </svg>
    </div>
    <div
      v-if="activeModule?.panel"
      class="left-collapse"
      :title="collapsed ? '展开面板' : '收起面板'"
      @click="setCollapsed(!collapsed)"
    >
      <svg viewBox="0 0 24 24" width="15" height="15" :style="{ transform: collapsed ? 'rotateY(180deg)' : 'none' }">
        <path fill="currentColor" :d="MENU_FOLD" />
      </svg>
    </div>
  </aside>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { NIcon } from 'naive-ui'
import { menuModules, type MenuModule } from '../menus'
import PlanPanel from './panels/PlanPanel.vue'

const route = useRoute()
const router = useRouter()

// 折叠状态会话间记忆
const COLLAPSE_KEY = 'gb-nav-panel-collapsed'
const collapsed = ref(localStorage.getItem(COLLAPSE_KEY) === '1')
const hovering = ref(false)

// remix 图标路径（与 pure-admin 同款）：双箭头 / 折叠菜单
const ARROW_LEFT_DOUBLE = 'M4.83582 12L11.0429 18.2071L12.4571 16.7929L7.66424 12L12.4571 7.20712L11.0429 5.79291L4.83582 12ZM10.4857 12L16.6928 18.2071L18.107 16.7929L13.3141 12L18.107 7.20712L16.6928 5.79291L10.4857 12Z'
const MENU_FOLD = 'M21 18v2H3v-2zM7 3.5v10l-5-5zM21 11v2h-9v-2zm0-7v2h-9V4z'
watch(collapsed, v => localStorage.setItem(COLLAPSE_KEY, v ? '1' : '0'))

const currentModule = computed(() => (route.name as string) || 'plan')
const activeModule = computed(() => menuModules.find(m => m.key === currentModule.value))

function setCollapsed(v: boolean) {
  collapsed.value = v
}

function goModule(m: MenuModule) {
  // 有子项的模块：折叠态下点击一级图标重新展开面板（spec：再次操作或点击一级图标可重新展开）
  if (m.panel && collapsed.value) collapsed.value = false
  if (currentModule.value !== m.key) router.push({ name: m.key })
}
</script>

<style scoped>
.sidebar-dual {
  flex: none;
  display: flex;
  position: relative;
  background: #1b1b19;
  border-right: 1px solid rgba(255,255,255,.05);
}

/* ---- 一级图标轨：图标 + 文字标签（pure-admin 风） ---- */
.rail {
  width: 64px;
  flex: none;
  display: flex;
  flex-direction: column;
  align-items: center;
  padding: 12px 0 48px;  /* 底部留给 left-collapse 条 */
  gap: 4px;
  border-right: 1px solid rgba(255,255,255,.05);
}
.rail-brand {
  width: 28px; height: 28px; border-radius: 7px;
  background: linear-gradient(135deg,#e8a33d,#4f6ddb);
  display: flex; align-items: center; justify-content: center;
  font-size: 14px; font-weight: 700; color: #fff;
  margin-bottom: 12px; cursor: default;
  flex: none;
}
.rail-item {
  width: 56px; height: 46px;
  display: flex; flex-direction: column; align-items: center; justify-content: center;
  gap: 3px;
  border-radius: 8px;
  color: #7a7468;
  cursor: pointer;
  position: relative;
  transition: background .12s, color .12s;
}
.rail-label {
  font-size: 10.5px; line-height: 1; letter-spacing: .2px;
  white-space: nowrap; user-select: none;
}
.rail-item:hover { background: rgba(255,255,255,.05); color: #eae6dc; }
.rail-item.active { color: #e8a33d; background: rgba(232,163,61,.12); }
/* 选中左侧指示条（VS Code 风） */
.rail-item.active::before {
  content: ""; position: absolute; left: -4px; top: 9px; bottom: 9px; width: 2px;
  background: #e8a33d; border-radius: 0 2px 2px 0;
}

/* ---- 二级面板：折叠时收缩为 54px 窄条，内容定宽裁切而非重排 ---- */
.panel {
  width: 220px;
  overflow: hidden;
  transition: width .18s ease;
}
.panel.collapsed { width: 54px; }
.panel-inner {
  width: 220px;   /* 内容始终按展开宽度排布，窄条态下自然裁切露首字 */
  height: 100%;
  display: flex;
  flex-direction: column;
  min-height: 0;
}
.panel-head {
  display: flex; align-items: center;
  padding: 14px 14px 8px;
}
.panel-title {
  font-size: 13px; font-weight: 700; color: #cfc9bc;
  letter-spacing: .5px;
  white-space: nowrap;
}
/* 窄条态：inner 跟随收缩，文本限宽出省略号（一字+…，不多不少） */
.panel.collapsed .panel-inner { width: 54px; }
.panel.collapsed .panel-head { padding: 14px 6px 8px; }
.panel.collapsed .panel-title {
  display: block; width: 100%;
  overflow: hidden; text-overflow: ellipsis;
}
/* 隐藏操作控件与次要信息，只留名称提示 */
.panel.collapsed :deep(.newtask-bar),
.panel.collapsed :deep(.search-box),
.panel.collapsed :deep(.chevron-toggle),
.panel.collapsed :deep(.group-count),
.panel.collapsed :deep(.group-add),
.panel.collapsed :deep(.plan-owner),
.panel.collapsed :deep(.run-status),
.panel.collapsed :deep(.plan-del) { display: none; }
/* 窄条态子菜单（组内方案项）无意义，整组隐藏只留分组层 */
.panel.collapsed :deep(.group-items) { display: none; }
.panel.collapsed :deep(.group-head) { padding: 2px 4px 5px; }
.panel.collapsed :deep(.plan-row) { padding: 6px 4px; }
.panel.collapsed :deep(.plan-line1) { gap: 0; padding-right: 0; }
/* 窄条态选中组可见：橙字 + 淡橙底 + 左缘橙条 */
.panel.collapsed :deep(.group-head.has-active) {
  background: rgba(232,163,61,.12);
  border-radius: 6px;
  position: relative;
}
.panel.collapsed :deep(.group-head.has-active .group-name) { color: #e8a33d; }
.panel.collapsed :deep(.group-head.has-active)::before {
  content: ""; position: absolute; left: -4px; top: 3px; bottom: 3px; width: 2px;
  background: #e8a33d; border-radius: 2px;
}
/* 名称限宽一字+省略号：max-width = 单字宽 + 省略号宽 */
.panel.collapsed :deep(.group-name),
.panel.collapsed :deep(.plan-name) {
  flex: none; min-width: 0; max-width: 25px;
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}

/* ---- pure-admin 式折叠控件 ---- */
/* 骑缝悬浮钮：垂直居中骑面板右缘，translate 半出；展开态随 hover 显现、折叠态常驻 */
.center-collapse {
  position: absolute;
  top: 50%;
  right: 2px;
  z-index: 1002;
  display: flex;
  align-items: center;
  justify-content: center;
  width: 24px;
  height: 34px;
  cursor: pointer;
  background: #26251f;
  border: 1px solid rgba(255,255,255,.1);
  border-radius: 4px;
  color: #b0a99c;
  transform: translate(12px, -50%);
  transition: background .12s, color .12s;
}
.center-collapse:hover { background: rgba(232,163,61,.18); color: #e8a33d; }
.center-collapse.is-collapsed { color: #e8a33d; }

/* 轨底全宽折叠条：图标 + 微阴影分隔 */
.left-collapse {
  position: absolute;
  bottom: 0;
  left: 0;
  width: 64px;
  height: 40px;
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  color: #7a7468;
  box-shadow: 0 0 6px -3px rgba(232,163,61,.5);
  transition: background .12s, color .12s;
}
.left-collapse:hover { background: rgba(232,163,61,.12); color: #e8a33d; }
</style>
