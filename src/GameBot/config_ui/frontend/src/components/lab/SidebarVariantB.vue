<template>
  <!-- 变体 B · 英雄标签风：紧凑单行卡片 + 英雄彩色 chip，组间细线分隔 -->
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
          <div class="plan-row">
            <span class="plan-name">{{ plan.name }}</span>
            <span
              v-if="plan.hero"
              class="hero-chip"
              :style="{ color: heroColor(plan.hero), background: heroColor(plan.hero) + '24' }"
            >{{ plan.hero }}</span>
          </div>
          <div class="plan-row sub">
            <span class="plan-meta">{{ plan.account }}</span>
            <span v-if="plan.running" class="run-pill">运行中</span>
          </div>
        </div>
      </div>
    </div>
  </LabShell>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import LabShell from './LabShell.vue'
import ChevronToggle from '../ChevronToggle.vue'
import { labGroups, heroColor, type LabGroup } from './labData'

const groups = ref<LabGroup[]>(labGroups.map(g => ({ ...g, plans: g.plans.map(p => ({ ...p })) })))
const activeId = ref('p1')

function toggle(id: string) {
  const g = groups.value.find(x => x.id === id)
  if (g) g.collapsed = !g.collapsed
}
</script>

<style scoped>
/* 组间细线分隔 */
.plan-group { padding-top: 8px; margin-top: 8px; border-top: 1px solid rgba(255, 255, 255, 0.06); }
.plan-group:first-child { padding-top: 0; margin-top: 0; border-top: none; }

/* 组头：13px 半粗，中等重量 */
.group-head {
  display: flex; align-items: center; gap: 6px;
  padding: 2px 6px 6px;
  cursor: pointer; user-select: none;
}
.group-head:hover :deep(.chevron-toggle) { color: #eae6dc; }
.group-name { font-size: 13px; color: #cfc9bc; font-weight: 600; letter-spacing: 0.3px; }
.group-count {
  font-size: 11px; color: #7a7468;
  margin-left: auto; padding-right: 2px;
}

.group-items { padding: 0 2px 2px; }

/* 方案卡：紧凑两行 */
.plan-card {
  position: relative;
  background: #242422;
  border-radius: 8px;
  padding: 7px 10px;
  margin-bottom: 4px;
  cursor: pointer;
  transition: background 0.12s;
}
.plan-card:hover { background: #2a2f3a; }
.plan-card.active { background: rgba(232,163,61, 0.14); }
.plan-card.active::before {
  content: ""; position: absolute; left: 0; top: 7px; bottom: 7px; width: 3px;
  background: #e8a33d; border-radius: 0 3px 3px 0;
}

.plan-row { display: flex; align-items: center; gap: 6px; }
.plan-row.sub { margin-top: 2px; }
.plan-name {
  font-size: 13.5px; font-weight: 600; line-height: 1.4;
  flex: 1; min-width: 0;
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}
.plan-meta {
  font-size: 11.5px; color: #7a7468; line-height: 1.4;
  flex: 1; min-width: 0;
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}

/* 英雄彩色 chip */
.hero-chip {
  flex: none;
  font-size: 11px; line-height: 16px;
  padding: 0 6px;
  border-radius: 4px;
  font-weight: 600;
}

.run-pill {
  flex: none;
  font-size: 11px; line-height: 15px;
  padding: 0 7px;
  border-radius: 8px;
  color: #4cc38a;
  background: rgba(76, 195, 138, 0.14);
}
</style>
