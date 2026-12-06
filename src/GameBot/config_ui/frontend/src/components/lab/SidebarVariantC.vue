<template>
  <!-- 变体 C · 极简线框风：无卡片底色，缩进竖线建立层级，依赖留白与线条 -->
  <LabShell>
    <div
      v-for="group in groups"
      :key="group.id"
      class="plan-group"
    >
      <div class="group-head" @click="toggle(group.id)">
        <ChevronToggle :open="!group.collapsed" />
        <span class="group-name">{{ group.name }}</span>
        <span class="group-count">{{ group.plans.length }}</span>
      </div>
      <div class="group-items" v-show="!group.collapsed">
        <div
          v-for="plan in group.plans"
          :key="plan.id"
          class="plan-row"
          :class="{ active: activeId === plan.id }"
          @click="activeId = plan.id"
        >
          <div class="plan-line1">
            <span class="plan-name">{{ plan.name }}</span>
            <span v-if="plan.running" class="run-status"><span class="dot"></span>运行中</span>
          </div>
          <div class="plan-meta">{{ plan.account }}</div>
        </div>
      </div>
    </div>
  </LabShell>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import LabShell from './LabShell.vue'
import ChevronToggle from '../ChevronToggle.vue'
import { labGroups, type LabGroup } from './labData'

const groups = ref<LabGroup[]>(labGroups.map(g => ({ ...g, plans: g.plans.map(p => ({ ...p })) })))
const activeId = ref('p1')

function toggle(id: string) {
  const g = groups.value.find(x => x.id === id)
  if (g) g.collapsed = !g.collapsed
}
</script>

<style scoped>
/* 组间距拉大 */
.plan-group { margin-bottom: 16px; }
.plan-group:last-child { margin-bottom: 0; }

/* 组头：13px 半粗 */
.group-head {
  display: flex; align-items: center; gap: 6px;
  padding: 2px 6px 5px;
  cursor: pointer; user-select: none;
}
.group-head:hover :deep(.chevron-toggle) { color: #eae6dc; }
.group-name { font-size: 13px; color: #cfc9bc; font-weight: 600; letter-spacing: 0.3px; }
.group-count {
  font-size: 11px; color: #7a7468;
  margin-left: auto; padding-right: 2px;
}

/* 组内缩进竖线：贯穿组内所有项（git graph / 缩进指南线） */
.group-items {
  position: relative;
  margin-left: 13px;
  padding-bottom: 2px;
}
.group-items::before {
  content: "";
  position: absolute; left: 0; top: 1px; bottom: 8px;
  width: 1px;
  background: rgba(255, 255, 255, 0.14);
}

/* 方案项：干净文字行，无卡片底色 */
.plan-row {
  position: relative;
  padding: 6px 8px 6px 13px;
  margin-bottom: 1px;
  border-radius: 0 6px 6px 0;
  cursor: pointer;
  transition: background 0.12s;
}
.plan-row:hover { background: rgba(255, 255, 255, 0.04); }
.plan-row.active { background: rgba(232,163,61, 0.12); }
/* 选中左侧粗竖条（压在缩进线上） */
.plan-row.active::before {
  content: "";
  position: absolute; left: -1px; top: 4px; bottom: 4px; width: 3px;
  background: #e8a33d; border-radius: 2px;
}

.plan-line1 { display: flex; align-items: center; gap: 8px; }
.plan-name { font-size: 13.5px; font-weight: 600; line-height: 1.4; flex: 1; min-width: 0; }
.plan-meta { font-size: 11.5px; color: #7a7468; margin-top: 1px; line-height: 1.35; }

/* 运行中：绿点 + 小号绿字 */
.run-status {
  flex: none;
  display: flex; align-items: center; gap: 4px;
  font-size: 11px; color: #4cc38a;
}
.dot {
  width: 6px; height: 6px; border-radius: 50%;
  background: #4cc38a;
  box-shadow: 0 0 6px rgba(76, 195, 138, 0.6);
}
</style>
