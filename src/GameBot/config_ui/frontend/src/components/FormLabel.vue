<script setup lang="ts">
// 表单 label 唯一入口：文本 + 可选 hint 提示图标。
// 设计约定（docs/guides/config-ui-design.md §2）：
// - 自明字段不传 hint；非自明必传
// - hint 支持多行（字符串数组或单个字符串）
// 禁止绕过本组件另写一次性 label+tooltip 结构
import { NTooltip, NIcon } from 'naive-ui'
import { HelpCircleOutline as HintIcon } from '@vicons/ionicons5'

const props = defineProps<{
  text: string
  hint?: string | string[]
  width?: number  // 宽提示（如运行模式多行详解）
}>()

const lines = computed(() => !props.hint ? [] : Array.isArray(props.hint) ? props.hint : [props.hint])
import { computed } from 'vue'
</script>

<template>
  <span class="form-label">
    <span class="form-label-text">{{ text }}</span>
    <n-tooltip v-if="lines.length" trigger="hover" :width="width">
      <template #trigger>
        <n-icon class="hint-icon" :size="16"><HintIcon /></n-icon>
      </template>
      <span class="usage-text">
        <span v-for="(l, i) in lines" :key="i" class="rm-line">{{ l }}</span>
      </span>
    </n-tooltip>
    <slot />
  </span>
</template>

<style scoped>
/* 宽度/颜色等布局样式由使用方 class（g-label/f-label）控制，组件只管内部结构 */
.form-label { display: inline-flex; align-items: center; gap: 0; }
.form-label-text { white-space: nowrap; }
.usage-text { white-space: normal; line-height: 1.6; }
</style>
