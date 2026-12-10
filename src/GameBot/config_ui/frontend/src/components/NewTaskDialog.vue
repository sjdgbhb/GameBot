<template>
  <n-modal
    :show="show"
    preset="card"
    title="新建任务"
    style="width: 520px"
    :bordered="false"
    @update:show="emit('update:show', $event)"
  >
    <div class="dlg-form">
      <div class="dlg-row">
        <div class="dlg-label">模板任务<span class="req">*</span></div>
        <n-select v-model:value="form.template" :options="templateOptions" placeholder="选择作为起点的模板" size="large" />
      </div>
      <div class="dlg-row">
        <div class="dlg-label">任务名称<span class="req">*</span><span v-if="duplicateName" class="inline-error">该玩家下已存在同名任务！</span></div>
        <n-input v-model:value="form.name" placeholder="给任务起个名字" size="large" maxlength="40" show-count @input="nameTouched = true" />
      </div>
      <div class="dlg-pair">
        <div class="dlg-row">
          <div class="dlg-label">玩家名<span class="req">*</span></div>
          <n-select v-model:value="form.account" :options="accountOptions" placeholder="KK 平台昵称" size="large" />
          <div class="dlg-hint">善木木、岁月神偷为真实用户数据，已冻结只读，不能用于新建测试任务。</div>
        </div>
        <div class="dlg-row" v-if="heroRelevant">
          <div class="dlg-label">英雄</div>
          <n-select v-model:value="form.hero" :options="heroOptions" placeholder="选择英雄" size="large" clearable />
        </div>
      </div>
    </div>
    <template #footer>
      <div class="dlg-footer">
        <n-button @click="close">取消</n-button>
        <n-button type="primary" :disabled="!canCreate" :loading="creating" @click="create">创建任务</n-button>
      </div>
    </template>
  </n-modal>
</template>

<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue'
import { NModal, NSelect, NInput, NButton, useMessage } from 'naive-ui'
import { useMockStore, isProtectedAccount } from '../store/mock'

const props = defineProps<{ show: boolean; initialTemplate?: string | null; allowedTemplates?: string[] | null }>()
const emit = defineEmits<{ 'update:show': [boolean] }>()

const store = useMockStore()
const message = useMessage()
const nameTouched = ref(false)
const creating = ref(false)
const form = reactive({ template: null as string | null, name: '', account: null as string | null, hero: null as string | null })

// 模板选项 = 真实任务类型；从分组入口打开时只保留该分组候选（风龙=两个风龙模板）
const templateOptions = computed(() => {
  if (!props.allowedTemplates?.length) return store.taskTemplates
  return store.taskTemplates.filter((t: any) => props.allowedTemplates!.includes(t.value))
})
const accountOptions = computed(() => store.accountOptions)
const heroOptions = computed(() => store.heroOptions)

// 英雄是否需要由模板任务类型决定：钓鱼/刷局数/定时退出/升级圣痕/节日活动不要求选择英雄
const HERO_FREE_TASK_KEYS = new Set(['others.fishing', 'others.fishing_planning', 'others.game_count', 'others.timed_quit', 'others.upgrade_stigmata', 'festival.ingame_special'])
const heroRelevant = computed(() => form.template !== null && !HERO_FREE_TASK_KEYS.has(form.template))

function templateMeta(taskKey: string | null) {
  return store.taskTemplates.find((t: any) => t.value === taskKey)
}

// 未手动改过名字时，跟随模板自动填默认名
watch(() => form.template, tpl => {
  if (!nameTouched.value && tpl) {
    const t = templateMeta(tpl)
    if (t) form.name = t.label
  }
})

// 打开对话框时重置（支持从组头 + 号带入预选模板；多模板分组不预选）
watch(() => props.show, v => {
  if (v) {
    form.template = props.initialTemplate ?? null
    form.name = ''
    form.account = null
    form.hero = null
    nameTouched.value = false
    const t = templateMeta(form.template)
    if (t) form.name = t.label
  }
})

// 前端先行拦截同名任务：同一玩家下任务名跨全部任务类型必须唯一，
// 因此旧英文自动名归一为中文后也不会绕过防重。
const duplicateName = computed(() => {
  const name = form.name.trim()
  if (!form.template || !form.account || !name) return false
  return store.planGroups
    .flatMap(g => g.plans)
    .some(p => p.account === form.account && p.name === name)
})
const canCreate = computed(() => !!(form.template && form.name.trim() && form.account && !isProtectedAccount(form.account) && !duplicateName.value))

function close() {
  emit('update:show', false)
}

async function create() {
  if (!canCreate.value || !form.template || creating.value) return
  creating.value = true
  try {
    await store.addPlan(form.template, {
      name: form.name.trim(),
      account: form.account!,
      heroKey: form.hero ?? undefined
    })
    close()
  } catch (e: any) {
    message.error('创建任务失败：' + (e?.message ?? e), { duration: 6000 })
  } finally {
    creating.value = false
  }
}
</script>

<style scoped>
.dlg-form { display: flex; flex-direction: column; gap: 20px; padding: 4px 2px; }
.dlg-row { flex: 1; min-width: 0; }
.dlg-label { font-size: 13.5px; font-weight: 600; color: #d2d7e0; margin-bottom: 8px; }
.req { color: #e06a8a; margin-left: 3px; }
.dlg-hint { font-size: 11.5px; color: #8a8478; margin-top: 7px; line-height: 1.5; }
.dlg-pair { display: flex; gap: 14px; }
.hero-hint { margin-top: -12px; }
.dlg-footer { display: flex; justify-content: flex-end; gap: 10px; }
</style>
