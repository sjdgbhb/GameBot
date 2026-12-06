<template>
  <div class="city-fields">
    <div class="form-row">
      <FormLabel class="f-label" text="任务方案" :hint="taskHint" />
      <div class="f-ctrl">
        <n-select
          v-model:value="city.selected"
          :options="variantOptions"
          size="medium"
          :disabled="disabled"
        />
      </div>
    </div>
    <div class="form-row">
      <FormLabel class="f-label" text="执行路线" hint="完成当前任务方案时走的路线；组合方案使用组合路线" />
      <div class="f-ctrl">
        <n-select
          :value="variantRoute"
          :options="routeOptions"
          size="medium"
          :disabled="disabled"
          @update:value="onRouteChange"
        />
      </div>
    </div>
    <div class="form-row">
      <FormLabel class="f-label" text="目标声望" hint="声望刷到这里就停止" />
      <div class="f-ctrl">
        <n-input-number
          :value="city.target_reputation"
          @update:value="v => city.target_reputation = v ?? 0"
          :min="0"
          size="medium"
          :show-button="false"
          style="width:100%"
          :disabled="disabled"
        />
      </div>
    </div>
    <div class="form-row">
      <FormLabel class="f-label" text="单次收益" hint="每完成一次任务大约获得多少声望" />
      <div class="f-ctrl">
        <n-input-number
          :value="city.reputation_per_run"
          @update:value="v => city.reputation_per_run = v ?? 1"
          :min="1"
          size="medium"
          :show-button="false"
          style="width:100%"
          :disabled="disabled"
        />
      </div>
    </div>
    <div class="form-row">
      <FormLabel class="f-label" text="轮次间隔" hint="两轮任务之间停留多久；怪物没刷新时脚本会自己等" />
      <div class="f-ctrl">
        <n-input-number
          :value="city.loop?.interval"
          @update:value="onIntervalChange"
          :min="0"
          :step="0.1"
          size="medium"
          :show-button="false"
          style="width:100%"
          :disabled="disabled"
        >
          <template #suffix><span class="unit-suffix">秒</span></template>
        </n-input-number>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { NInputNumber, NSelect } from 'naive-ui'
import FormLabel from './FormLabel.vue'

const props = defineProps<{
  city: any
  routeOptions: { label: string; value: string }[]
  disabled?: boolean
  taskHint?: string
}>()

const variantOptions = computed(() =>
  (props.city?.variants ?? []).map((v: any) => ({ label: v.label || v.key, value: v.key }))
)

const selectedVariant = computed(() => {
  const variants = props.city?.variants ?? []
  return variants.find((v: any) => v.key === props.city?.selected) ?? variants[0] ?? null
})

const variantRoute = computed(() =>
  selectedVariant.value?.route_segments?.[0]?.route ?? props.city?.route ?? ''
)

function onRouteChange(routeId: string) {
  const variant = selectedVariant.value
  if (variant?.route_segments?.length) variant.route_segments[0].route = routeId
  else if (props.city) props.city.route = routeId
}

function onIntervalChange(value: number | null) {
  if (!props.city.loop) props.city.loop = {}
  props.city.loop.interval = value ?? 1.5
}
</script>

<style scoped>
.city-fields {
  display: grid;
  grid-template-columns: repeat(auto-fill, 310px);
  column-gap: 28px;
  justify-content: start;
}
</style>
