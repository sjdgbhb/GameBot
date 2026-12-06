<template>
  <!-- 可复用展开/折叠箭头：chevron 粗实图标，替代 naive-ui 小三角 caret。
       用法：<ChevronToggle :open="!group.collapsed" />，hover 变色由父级 .group-head:hover 触发 -->
  <n-icon :size="16" class="chevron-toggle">
    <ChevronDown v-if="open" />
    <ChevronForward v-else />
  </n-icon>
</template>

<script setup lang="ts">
import { NIcon } from 'naive-ui'
import { ChevronDown, ChevronForward } from '@vicons/ionicons5'

defineProps<{ open: boolean }>()
</script>

<style scoped>
.chevron-toggle {
  color: #7a7468;
  flex: none;
  display: flex;
  align-items: center;
  transition: color 0.12s;
}
/* 父级行 hover 时箭头变亮：在使用方写 `.group-head:hover .chevron-toggle { color:#eae6dc }` */
</style>
