<template>
  <aside class="sidebar">
    <!-- Logo 区 -->
    <div class="brand">
      <div class="brand-mark">G</div>
      <div>
        <div class="brand-name">GameBot 控制台</div>
        <div class="brand-sub">九种兵器2 · 自动化</div>
      </div>
    </div>

    <!-- 主导航 -->
    <nav class="nav">
      <div
        v-for="item in navItems"
        :key="item.route"
        class="nav-item"
        :class="{ active: currentRoute === item.route }"
        @click="go(item.route)"
      >
        <n-icon class="nav-ico" :size="17"><component :is="item.icon" /></n-icon>
        {{ item.label }}
      </div>
    </nav>

    <!-- 方案面板（仅方案页显示） -->
    <div class="plan-pane" v-show="currentRoute === 'plan'">
      <!-- 新建入口常驻面板顶部，不随树内容/滚动变化 -->
      <div class="newtask-bar">
        <button class="btn-new" @click="showNewTask = true">
          <n-icon :size="14" style="vertical-align:-2px;margin-right:4px"><AddOutline /></n-icon>新建任务
        </button>
      </div>
      <div class="search-box">
        <n-input v-model:value="keyword" placeholder="搜索任务…" size="medium" clearable>
          <template #prefix>
            <n-icon :size="15"><SearchOutline /></n-icon>
          </template>
        </n-input>
      </div>

      <div class="plan-list">
        <div
          v-for="group in filteredGroups"
          :key="group.id"
          class="plan-group"
          :class="{ collapsed: group.collapsed }"
        >
          <div class="group-head" @click="store.toggleGroup(group.id)">
            <ChevronToggle :open="!group.collapsed" />
            <span class="group-name">{{ group.name }}</span>
            <span class="group-count">{{ group.plans.length }}</span>
            <span
              class="group-add"
              :title="`以「${group.name}」为模板新建任务`"
              @click.stop="newTaskFrom(group.id)"
            ><n-icon :size="14"><AddOutline /></n-icon></span>
          </div>
          <div class="group-items" v-show="!group.collapsed">
            <div
              v-for="plan in group.plans"
              :key="plan.id"
              class="plan-row"
              :class="{ active: store.activePlanId === plan.id }"
              @click="store.selectPlan(plan.id)"
            >
              <div class="plan-line1">
                <span class="plan-name" :title="plan.name">{{ plan.name }}</span>
                <span class="plan-owner" :title="plan.account" :style="ownerStyle(plan.account)">{{ plan.account }}</span>
                <span v-if="plan.running" class="run-status"><span class="dot"></span>运行中</span>
                <n-popconfirm @positive-click="store.removePlan(plan.id)" positive-text="删除" negative-text="取消">
                  <template #trigger>
                    <span class="plan-del" title="删除任务" @click.stop><n-icon :size="13"><CloseOutline /></n-icon></span>
                  </template>
                  删除任务「{{ plan.name }}」？
                </n-popconfirm>
              </div>
            </div>
          </div>
        </div>

        <!-- 空状态：一个任务都没有时引导创建 -->
        <div v-if="isEmpty" class="plan-empty">
          <div class="empty-title">还没有任务</div>
          <div class="empty-desc">从模板任务创建你的第一个任务，<br>模板自带全部默认参数，改完就能跑</div>
        </div>
      </div>

    </div>

    <NewTaskDialog v-model:show="showNewTask" :initial-template="initialTemplate" />
  </aside>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { NIcon, NInput, NPopconfirm } from 'naive-ui'
import {
  GridOutline,
  PeopleOutline,
  HelpCircleOutline,
  SettingsOutline,
  SearchOutline,
  AddOutline,
  CloseOutline
} from '@vicons/ionicons5'
import { useMockStore } from '../store/mock'
import ChevronToggle from './ChevronToggle.vue'
import NewTaskDialog from './NewTaskDialog.vue'

const store = useMockStore()
const route = useRoute()
const router = useRouter()
const keyword = ref('')
const showNewTask = ref(false)
const initialTemplate = ref<string | null>(null)

// 组头 + 号：以该组模板为起点新建（跳过模板选择一步）
function newTaskFrom(groupId: string) {
  initialTemplate.value = groupId
  showNewTask.value = true
}

const navItems = [
  { route: 'plan', label: '任务', icon: GridOutline },
  { route: 'account', label: '账号管理', icon: PeopleOutline },
  { route: 'guide', label: '使用说明', icon: HelpCircleOutline },
  { route: 'setting', label: '系统设置', icon: SettingsOutline }
]

const currentRoute = computed(() => (route.name as string) || 'plan')

function go(name: string) {
  router.push({ name })
}

const filteredGroups = computed(() => {
  const kw = keyword.value.trim()
  if (!kw) return store.planGroups
  return store.planGroups
    .map(g => ({ ...g, plans: g.plans.filter(p => p.name.includes(kw) || p.account.includes(kw)) }))
    .filter(g => g.plans.length > 0)
})

// 空状态：过滤后无结果且确实没有任何任务（搜索无匹配时tree为空但不算初始空态）
const isEmpty = computed(() => {
  const total = store.planGroups.reduce((n, g) => n + g.plans.length, 0)
  return total === 0
})

// 账号专属色：纯彩色文字（无底色，密集列表不噪），多开一眼辨号
function ownerStyle(account: string) {
  const color = store.accounts.find(a => a.nickname === account)?.color ?? '#b0a99c'
  return { color }
}
</script>

<style scoped>
.sidebar {
  width: 250px;
  flex: none;
  background: #1b1b19;
  border-right: 1px solid rgba(255,255,255,.05);
  display: flex;
  flex-direction: column;
}

/* logo 区 */
.brand { padding: 16px 18px 12px; display: flex; align-items: center; gap: 10px; }
.brand-mark {
  width: 26px; height: 26px; border-radius: 7px; flex: none;
  background: linear-gradient(135deg,#e8a33d,#4f6ddb);
  display: flex; align-items: center; justify-content: center;
  font-size: 13px; font-weight: 700; color: #fff;
}
.brand-name { font-size: 14px; font-weight: 600; letter-spacing: .3px; }
.brand-sub { font-size: 11px; color: #7a7468; margin-top: 1px; }

/* 主导航 */
.nav { padding: 2px 10px 10px; border-bottom: 1px solid rgba(255,255,255,.05); }
.nav-item {
  position: relative;
  display: flex; align-items: center; gap: 11px;
  height: 42px; padding: 0 13px 0 15px;
  border-radius: 7px;
  font-size: 15px; color: #b0a99c;
  cursor: pointer; margin-bottom: 2px;
  transition: background .12s;
}
.nav-item:hover { background: rgba(255,255,255,.04); color: #eae6dc; }
.nav-item.active { background: rgba(232,163,61,.12); color: #eae6dc; font-weight: 600; }
.nav-item.active::before {
  content: ""; position: absolute; left: 0; top: 8px; bottom: 8px; width: 3px;
  background: #e8a33d; border-radius: 0 3px 3px 0;
}
.nav-ico { width: 22px; flex: none; display: flex; align-items: center; justify-content: center; color: #7a7468; }
.nav-item.active .nav-ico { color: #e8a33d; }

/* 方案面板 */
.plan-pane { flex: 1; display: flex; flex-direction: column; min-height: 0; }
.newtask-bar { padding: 12px 14px 2px; }
.search-box { margin: 10px 14px 10px; }

/* 空状态引导 */
.plan-empty {
  padding: 40px 20px; text-align: center;
}
.empty-title { font-size: 13.5px; font-weight: 600; color: #b0a99c; }
.empty-desc { font-size: 12px; color: #7a7468; line-height: 1.7; margin-top: 8px; }
.plan-list { flex: 1; overflow-y: auto; padding: 0 10px 10px; }

/* 组间距拉大（变体 C 极简线框风） */
.plan-group { margin-bottom: 16px; }
.plan-group:last-child { margin-bottom: 0; }

.group-head {
  display: flex; align-items: center; gap: 6px;
  padding: 2px 6px 5px; cursor: pointer; user-select: none;
}
.group-head:hover :deep(.chevron-toggle) { color: #eae6dc; }
.group-name { font-size: 13px; color: #cfc9bc; font-weight: 600; letter-spacing: .3px; }
.group-count {
  font-size: 11px; color: #7a7468;
  margin-left: auto; padding-right: 2px;
}
/* 组内快速新建：悬停组头才显现，平时不占位添乱 */
.group-add {
  display: flex; align-items: center; justify-content: center;
  width: 18px; height: 18px; border-radius: 4px;
  color: #8a8478; opacity: 0; cursor: pointer;
  transition: opacity .12s, background .12s;
}
.group-head:hover .group-add { opacity: 1; }
.group-add:hover { background: rgba(232,163,61,.18); color: #e8a33d; }

/* 组内缩进竖线：贯穿组内所有项，建立层级 */
.group-items {
  position: relative;
  margin-left: 13px;
  padding-bottom: 2px;
}
.group-items::before {
  content: "";
  position: absolute; left: 0; top: 1px; bottom: 8px;
  width: 1px;
  background: rgba(255,255,255,.14);
}

/* 方案项：干净文字行，无卡片底色 */
.plan-row {
  position: relative;
  padding: 6px 8px 6px 13px;
  margin-bottom: 1px;
  border-radius: 0 6px 6px 0;
  cursor: pointer;
  transition: background .12s;
}
.plan-row:hover { background: rgba(255,255,255,.04); }
.plan-row.active { background: rgba(232,163,61,.12); }
/* 选中左侧粗竖条（压在缩进线上） */
.plan-row.active::before {
  content: ""; position: absolute; left: -1px; top: 4px; bottom: 4px; width: 3px;
  background: #e8a33d; border-radius: 2px;
}

.plan-line1 { display: flex; align-items: center; gap: 8px; }
.plan-name {
  font-size: 13.5px; font-weight: 600; line-height: 1.4; flex: none; max-width: 60%;
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
/* 账号后缀：纯彩色文字（颜色由内联 style 按账号色注入），次级但可辨 */
.plan-owner {
  font-size: 11.5px; font-weight: 600; line-height: 1.4;
  flex: none; max-width: 45%;
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
/* 运行状态永远靠右 */
.run-status { margin-left: auto; }

/* 删除入口：悬停行才显现，钉在行右缘 */
.plan-del {
  position: absolute; right: 6px; top: 50%; transform: translateY(-50%);
  display: flex; align-items: center; justify-content: center;
  width: 18px; height: 18px; border-radius: 4px;
  color: #8a8478; opacity: 0; cursor: pointer;
  transition: opacity .12s, background .12s;
}
.plan-row:hover .plan-del { opacity: 1; }
.plan-del:hover { background: rgba(224,106,138,.18); color: #e06a8a; }
/* 悬停时给右侧腾出删除图标的位置 */
.plan-row:hover .run-status { margin-right: 18px; }

/* 运行中：绿点 + 小号绿字 */
.run-status {
  flex: none;
  display: flex; align-items: center; gap: 4px;
  font-size: 11px; color: #4cc38a;
}
.dot { width: 6px; height: 6px; border-radius: 50%; background: #4cc38a; box-shadow: 0 0 6px rgba(76,195,138,.6); }

.sidebar-footer { margin-top: auto; padding: 12px 14px; border-top: 1px solid rgba(255,255,255,.05); }
.btn-new {
  width: 100%; height: 38px;
  background: rgba(232,163,61,.14);
  border: 1px solid rgba(232,163,61,.35);
  border-radius: 7px;
  color: #e8a33d; font-size: 13.5px; font-weight: 600; cursor: pointer;
  transition: all .15s; font-family: inherit;
}
.btn-new:hover { background: rgba(232,163,61,.24); color: #f5c877; border-color: rgba(232,163,61,.55); }
</style>
