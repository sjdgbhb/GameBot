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
        <div class="dlg-label">任务名称<span class="req">*</span></div>
        <n-input v-model:value="form.name" placeholder="给任务起个名字" size="large" @input="nameTouched = true" />
      </div>
      <div class="dlg-pair">
        <div class="dlg-row">
          <div class="dlg-label">玩家名<span class="req">*</span></div>
          <n-select v-model:value="form.account" :options="accountOptions" placeholder="KK 平台昵称" size="large" />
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
        <n-button type="primary" :disabled="!canCreate" @click="create">创建任务</n-button>
      </div>
    </template>
  </n-modal>
</template>

<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue'
import { NModal, NSelect, NInput, NButton } from 'naive-ui'
import { useMockStore } from '../store/mock'

const props = defineProps<{ show: boolean; initialTemplate?: string | null }>()
const emit = defineEmits<{ 'update:show': [boolean] }>()

const store = useMockStore()
const nameTouched = ref(false)
const form = reactive({ template: null as string | null, name: '', account: null as string | null, hero: null as string | null })

// 模板选项 = 各任务类型（侧栏分组即模板任务）
const templateOptions = computed(() => store.planGroups.map(g => ({ label: g.name, value: g.id })))
const accountOptions = computed(() => store.accounts.map(a => ({ label: a.nickname, value: a.nickname })))
const heroOptions = computed(() => store.heroOptions)

// 英雄是否需要由模板任务类型决定（原型：钓鱼挂机英雄无关，其余相关）
const heroRelevant = computed(() => form.template !== null && form.template !== 'others.fishing')

// 未手动改过名字时，跟随模板自动填默认名
watch(() => form.template, tpl => {
  if (!nameTouched.value && tpl) {
    const g = store.planGroups.find(x => x.id === tpl)
    if (g) form.name = g.name
  }
})

// 打开对话框时重置（支持从组头 + 号带入预选模板）
watch(() => props.show, v => {
  if (v) {
    form.template = props.initialTemplate ?? null
    form.name = ''
    form.account = null
    form.hero = null
    nameTouched.value = false
    if (form.template) {
      const g = store.planGroups.find(x => x.id === form.template)
      if (g) form.name = g.name
    }
  }
})

const canCreate = computed(() => !!(form.template && form.name.trim() && form.account))

function close() {
  emit('update:show', false)
}

function create() {
  if (!canCreate.value || !form.template) return
  store.addPlan(form.template, {
    name: form.name.trim(),
    account: form.account!,
    heroKey: form.hero ?? undefined
  })
  close()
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
