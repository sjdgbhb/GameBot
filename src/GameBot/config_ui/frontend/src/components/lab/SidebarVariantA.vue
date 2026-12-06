<template>
  <!-- 变体 A · VSCode 风：组头降级为小字标签，方案为实体卡片，运行中用绿色药丸 -->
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
          class="plan-card"
          :class="{ active: activeId === plan.id }"
          @click="activeId = plan.id"
        >
          <div class="plan-top">
            <span class="plan-name">{{ plan.name }}</span>
            <span v-if="plan.running" class="run-pill">运行中</span>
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
.plan-group { margin-bottom: 4px; }

/* 组头：小字标签，灰色，字距拉开，不占行高 */
.group-head {
  display: flex; align-items: center; gap: 6px;
  padding: 6px 6px 4px;
  cursor: pointer; user-select: none;
}
.group-head:hover :deep(.chevron-toggle) { color: #eae6dc; }
.group-name {
  font-size: 12px; color: #7a7468; font-weight: 600;
  letter-spacing: 1.5px;
}
.group-count {
  font-size: 11px; color: #565d68;
  margin-left: auto; padding-right: 2px;
}

.group-items { padding: 2px 2px 0; }

/* 方案卡：实体卡片 */
.plan-card {
  position: relative;
  background: #242422;
  border-radius: 8px;
  padding: 10px 12px;
  margin-bottom: 4px;
  cursor: pointer;
  transition: background 0.12s;
}
.plan-card:hover { background: #2a2f3a; }
.plan-card.active {
  background: rgba(232,163,61, 0.14);
}
.plan-card.active::before {
  content: ""; position: absolute; left: 0; top: 8px; bottom: 8px; width: 3px;
  background: #e8a33d; border-radius: 0 3px 3px 0;
}

.plan-top { display: flex; align-items: center; gap: 8px; }
.plan-name { font-size: 14px; font-weight: 600; line-height: 1.35; flex: 1; min-width: 0; }
.plan-meta { font-size: 12px; color: #7a7468; margin-top: 3px; line-height: 1.3; }

/* 运行中：绿色药丸 */
.run-pill {
  flex: none;
  font-size: 11px; line-height: 17px;
  padding: 0 8px;
  border-radius: 9px;
  color: #4cc38a;
  background: rgba(76, 195, 138, 0.14);
}
</style>
