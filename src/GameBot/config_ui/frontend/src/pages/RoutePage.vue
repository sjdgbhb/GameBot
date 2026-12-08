<template>
  <div class="scroll-page route-page">
    <div class="main-head">
      <div>
        <div class="main-title">路线管理</div>
        <div class="main-crumb">路线管理只维护作业轨迹；移动事实/传送/物品落点由世界模型管理，系统轨迹只读可 fork</div>
      </div>
      <div class="head-actions">
        <n-button type="primary" @click="openCreate('execution')">新建作业轨迹</n-button>
      </div>
    </div>

    <n-alert v-if="error" type="error" closable class="route-alert" @close="error = ''">{{ error }}</n-alert>

    <div class="route-layout">
      <n-card class="route-list-card" :bordered="true">
        <template #header>
          <div class="gb-card-title">路线列表</div>
          <div class="gb-card-sub">共 {{ allRoutes.length }} 条 · 按类型分组，显示引用计数</div>
        </template>
        <div v-for="type in routeTypes" :key="type.key" class="route-group">
          <div class="route-group-title">{{ type.label }}</div>
          <div
            v-for="r in grouped[type.key]" :key="r.id"
            class="route-row" :class="{ active: selectedId === r.id, readonly: r.readonly }"
            @click="select(r)"
          >
            <div class="route-row-main">
              <div class="route-name">{{ r.name || r.id }}</div>
              <div class="route-id">{{ r.id }}</div>
            </div>
            <div class="route-row-side">
              <n-tag size="small" :bordered="false" :type="r.readonly ? 'default' : 'success'">{{ r.readonly ? '系统' : '用户' }}</n-tag>
              <span class="ref-count">{{ r.reference_count ?? 0 }} 引用</span>
            </div>
          </div>
          <div v-if="!grouped[type.key].length" class="empty-tip">暂无{{ type.label }}</div>
        </div>
      </n-card>

      <n-card v-if="selected" class="route-detail-card" :bordered="true">
        <template #header>
          <div class="gb-card-title">
            {{ selected.name || selected.id }}
            <n-tag size="small" :bordered="false" :type="selected.readonly ? 'default' : 'success'">{{ selected.readonly ? '系统只读' : '用户可编辑' }}</n-tag>
          </div>
          <div class="gb-card-sub">{{ selected.id }} · 作业轨迹</div>
        </template>
        <template #header-extra>
          <div class="detail-actions">
            <n-button size="small" @click="openFork">以模板创建</n-button>
            <n-button v-if="!selected.readonly" size="small" type="primary" :loading="saving" @click="save">保存</n-button>
            <n-popconfirm v-if="!selected.readonly" positive-text="删除" negative-text="取消" :positive-button-props="{ type: 'error' }" @positive-click="remove">
              <template #trigger><n-button size="small" type="error" quaternary>删除</n-button></template>
              删除该用户路线？被引用时后端会拒绝并列出引用方。
            </n-popconfirm>
          </div>
        </template>

        <n-alert v-if="(selected.references ?? []).length > 1" type="warning" class="impact-alert" :bordered="false">
          修改后将影响以下任务/补丁：
          <span v-for="(ref, i) in selected.references" :key="i" class="impact-item">{{ ref.label }}</span>
        </n-alert>

        <div class="form-grid-two">
          <div>
            <div class="dlg-label">显示名</div>
            <n-input v-model:value="edit.name" :disabled="selected.readonly" />
          </div>
          <div>
            <div class="dlg-label">类型</div>
            <n-input :value="selected.type === 'execution' ? '执行路线' : '导航路线'" disabled />
          </div>
        </div>

        <template v-if="selected.type === 'navigation'">
          <div class="sec-title">导航结构</div>
          <div class="form-grid-two">
            <div><div class="dlg-label">起点（锚点/区域）</div><n-input v-model:value="navContent.from" :disabled="selected.readonly" placeholder="forest_city.diana" /></div>
            <div><div class="dlg-label">终点锚点</div><n-input v-model:value="navContent.to" :disabled="selected.readonly" placeholder="forest_city.fishing_spot" /></div>
            <div><div class="dlg-label">耗时（秒）</div><n-input-number v-model:value="navContent.time" :min="0" :disabled="selected.readonly" style="width:100%" /></div>
            <div><div class="dlg-label">移动方式</div><n-select v-model:value="navContent.walk_mode" :disabled="selected.readonly" :options="walkModeOptions" /></div>
          </div>
          <div class="sec-title">传送/途经点（JSON）</div>
          <n-input v-model:value="navExtraJson" type="textarea" :autosize="{ minRows: 4, maxRows: 10 }" :disabled="selected.readonly" placeholder='{"points":[]}' />
        </template>

        <template v-else>
          <div class="sec-title">轨迹元数据</div>
          <div class="form-grid-two">
            <div><div class="dlg-label">所属场景</div><n-input v-model:value="execMeta.scene" :disabled="selected.readonly" placeholder="如 endless" /></div>
            <div><div class="dlg-label">用途</div><n-input v-model:value="execMeta.purpose" :disabled="selected.readonly" placeholder="如 atomic / patrol" /></div>
          </div>
          <div class="sec-title">作业点位（{{ execPoints.length }} 节点）</div>
          <div class="point-table">
            <div class="point-head point-grid">
              <span>节点</span><span>锚点引用</span><span>偏移 x/y</span><span>停留</span><span>动作</span><span></span>
            </div>
            <div v-for="(p, i) in execPoints" :key="i" class="point-grid point-row">
              <n-input v-model:value="p.desc" size="small" :disabled="selected.readonly" placeholder="节点名" />
              <n-input v-model:value="p.anchor" size="small" :disabled="selected.readonly" placeholder="scene.anchor" />
              <div class="xy"><n-input-number v-model:value="p.offset_x" size="small" :show-button="false" :disabled="selected.readonly" /><n-input-number v-model:value="p.offset_y" size="small" :show-button="false" :disabled="selected.readonly" /></div>
              <n-input-number v-model:value="p.time" size="small" :min="0" :show-button="false" :disabled="selected.readonly" />
              <n-input v-model:value="p.actions_json" size="small" :disabled="selected.readonly" placeholder='[{"type":"msg","content":"-rw"}]' />
              <n-button size="tiny" quaternary type="error" :disabled="selected.readonly" @click="execPoints.splice(i, 1)">删</n-button>
            </div>
          </div>
          <n-button v-if="!selected.readonly" size="small" dashed class="add-point" @click="addPoint">添加节点</n-button>
        </template>
      </n-card>
    </div>

    <n-modal v-model:show="showCreate" preset="card" :title="createMode === 'fork' ? '以模板创建路线' : '新建路线'" style="width:460px">
      <div class="dlg-form">
        <div><div class="dlg-label">路线 id<span class="req">*</span></div><n-input v-model:value="createForm.id" placeholder="如 my_endless 或 forest_city.my_route" /></div>
        <div><div class="dlg-label">显示名<span class="req">*</span></div><n-input v-model:value="createForm.name" /></div>
        <div v-if="createMode === 'blank'"><div class="dlg-label">类型</div><n-select v-model:value="createForm.type" :options="typeOptions" /></div>
        <div class="dlg-footer"><n-button @click="showCreate = false">取消</n-button><n-button type="primary" @click="confirmCreate">创建</n-button></div>
      </div>
    </n-modal>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { NAlert, NButton, NCard, NInput, NInputNumber, NModal, NPopconfirm, NSelect, NTag, useMessage } from 'naive-ui'
import { api } from '../api'

const message = useMessage()
const allRoutes = ref<any[]>([])
const selectedId = ref('')
const selected = ref<any | null>(null)
const error = ref('')
const saving = ref(false)
const showCreate = ref(false)
const createMode = ref<'blank' | 'fork'>('blank')
const createForm = reactive({ id: '', name: '', type: 'execution' })
const edit = reactive({ name: '' })
const execPoints = ref<any[]>([])
const execMeta = reactive({ scene: '', purpose: '', return_anchor: '' })
const navContent = reactive<any>({ from: '', to: '', time: 0, walk_mode: 2 })
const navExtraJson = ref('{}')

const routeTypes = [
  { key: 'execution', label: '作业轨迹' }
]
const typeOptions = routeTypes.map(x => ({ label: x.label, value: x.key }))
const walkModeOptions = [
  { label: '右键移动', value: 0 },
  { label: 'A地板', value: 1 },
  { label: 'M键', value: 2 }
]
const grouped = computed<Record<string, any[]>>(() => ({
  execution: allRoutes.value.filter(r => r.type === 'execution'),
  navigation: allRoutes.value.filter(r => r.type === 'navigation')
}))

function pair(arr: any, xkey: string, ykey: string) {
  return Array.isArray(arr) ? { [xkey]: arr[0], [ykey]: arr[1] } : { [xkey]: null, [ykey]: null }
}

function loadEditor(row: any) {
  edit.name = row.name ?? row.id
  if (row.type === 'execution') {
    execMeta.scene = row.content?.scene ?? ''
    execMeta.purpose = row.content?.purpose ?? ''
    execMeta.return_anchor = row.content?.return_anchor ?? ''
    execPoints.value = (row.content?.points ?? []).map((p: any) => ({
      ...p,
      ...pair(p.offset ?? [0, 0], 'offset_x', 'offset_y'),
      actions_json: JSON.stringify(p.actions ?? [], null, 0)
    }))
  } else {
    const c = row.content ?? {}
    navContent.from = c.from ?? ''
    navContent.to = c.to ?? ''
    navContent.time = c.time ?? 0
    navContent.walk_mode = c.walk_mode ?? 2
    const extra = { ...c }
    delete extra.from; delete extra.to; delete extra.time; delete extra.walk_mode
    navExtraJson.value = JSON.stringify(extra, null, 2)
  }
}

async function refresh(keep = true) {
  const data = await api.routes()
  allRoutes.value = [...(data.system ?? []), ...(data.user ?? [])]
  if (keep && selectedId.value) {
    const hit = allRoutes.value.find(r => r.id === selectedId.value)
    if (hit) select(hit)
  } else if (allRoutes.value.length) {
    select(allRoutes.value[0])
  }
}

function select(row: any) {
  selectedId.value = row.id
  selected.value = row
  loadEditor(row)
}

function serializeContent() {
  if (!selected.value) return {}
  if (selected.value.type === 'navigation') {
    let extra: any = {}
    try { extra = JSON.parse(navExtraJson.value || '{}') } catch { throw new Error('导航扩展字段 JSON 格式错误') }
    return { ...extra, from: navContent.from, to: navContent.to, time: navContent.time ?? 0, walk_mode: navContent.walk_mode ?? 2 }
  }
  return {
    scene: execMeta.scene,
    purpose: execMeta.purpose,
    ...(execMeta.return_anchor ? { return_anchor: execMeta.return_anchor } : {}),
    points: execPoints.value.map(p => {
      let actions = []
      try { actions = JSON.parse(p.actions_json || '[]') } catch { throw new Error(`节点 ${p.desc || ''} 的动作 JSON 格式错误`) }
      const out: any = { ...p, actions }
      for (const k of ['offset_x', 'offset_y', 'actions_json', 'mini_coords', 'coords', 'mini_x', 'mini_y', 'x', 'y']) delete out[k]
      out.anchor = p.anchor || ''
      out.offset = [p.offset_x ?? 0, p.offset_y ?? 0]
      return out
    })
  }
}

function addPoint() {
  execPoints.value.push({ desc: '', anchor: execMeta.scene ? `${execMeta.scene}.` : '', offset_x: 0, offset_y: 0, time: 5, walk_mode: 0, actions_json: '[]' })
}

async function save() {
  if (!selected.value) return
  saving.value = true
  error.value = ''
  try {
    await api.updateRoute(selected.value.id, { name: edit.name, content: serializeContent() })
    message.success('路线已保存')
    await refresh()
  } catch (e: any) {
    error.value = e.message
  } finally {
    saving.value = false
  }
}

async function remove() {
  if (!selected.value) return
  try {
    await api.deleteRoute(selected.value.id)
    message.success('路线已删除')
    selectedId.value = ''
    selected.value = null
    await refresh(false)
  } catch (e: any) {
    error.value = e.message
  }
}

function openCreate(type: string) {
  createMode.value = 'blank'
  createForm.id = ''
  createForm.name = ''
  createForm.type = type
  showCreate.value = true
}

function openFork() {
  if (!selected.value) return
  createMode.value = 'fork'
  // 导航路线 id 必须保留 `<场景>.<局部id>` 点分结构；执行路线本来不含点。
  createForm.id = selected.value.id + '_copy'
  createForm.name = (selected.value.name || selected.value.id) + ' 副本'
  showCreate.value = true
}

function blankContent(type: string) {
  return type === 'navigation'
    ? { from: '', to: '', time: 0, walk_mode: 2 }
    : { scene: '', purpose: '', points: [] }
}

async function confirmCreate() {
  try {
    if (createMode.value === 'fork') {
      await api.forkRoute({ source_id: selected.value.id, id: createForm.id, name: createForm.name })
    } else {
      await api.createRoute({ id: createForm.id, name: createForm.name, type: createForm.type, content: blankContent(createForm.type) })
    }
    showCreate.value = false
    message.success('路线已创建')
    await refresh(false)
    const hit = allRoutes.value.find(r => r.id === createForm.id)
    if (hit) select(hit)
  } catch (e: any) {
    error.value = e.message
  }
}

onMounted(() => refresh(false).catch(e => { error.value = e.message }))
</script>

<style scoped>
.route-page { padding: 22px; }
.route-alert { margin-bottom: 14px; }
.route-layout { display: grid; grid-template-columns: 380px minmax(0, 1fr); gap: 16px; align-items: start; }
.route-group + .route-group { margin-top: 16px; }
.route-group-title { font-size: 12px; color: #8a8478; font-weight: 700; letter-spacing: .5px; margin: 0 0 8px; }
.route-row { display: flex; align-items: center; justify-content: space-between; gap: 10px; padding: 10px; border: 1px solid rgba(255,255,255,.06); border-radius: 8px; margin-bottom: 7px; cursor: pointer; }
.route-row:hover, .route-row.active { border-color: rgba(232,190,105,.55); background: rgba(232,190,105,.06); }
.route-row.readonly { opacity: .82; }
.route-name { font-weight: 650; color: #ddd6c8; }
.route-id { font-size: 11px; color: #7a7468; font-family: Consolas, monospace; }
.route-row-side { display: flex; flex-direction: column; align-items: flex-end; gap: 4px; }
.ref-count { font-size: 11px; color: #8a8478; }
.empty-tip { color: #706a60; font-size: 12px; padding: 8px; }
.detail-actions { display: flex; gap: 8px; align-items: center; }
.impact-alert { margin-bottom: 14px; }
.impact-item { display: inline-block; margin: 2px 6px 2px 0; padding: 1px 6px; border-radius: 5px; background: rgba(232,163,61,.12); }
.form-grid-two { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; margin-bottom: 14px; }
.sec-title { font-weight: 700; color: #d2cabc; margin: 16px 0 10px; }
.point-table { border: 1px solid rgba(255,255,255,.06); border-radius: 8px; overflow: hidden; }
.point-grid { display: grid; grid-template-columns: 1.1fr 1.4fr 1fr 76px 1.5fr 40px; gap: 7px; align-items: center; padding: 7px; }
.point-head { color: #8a8478; font-size: 11px; background: rgba(255,255,255,.03); }
.point-row + .point-row { border-top: 1px solid rgba(255,255,255,.05); }
.xy { display: grid; grid-template-columns: 1fr 1fr; gap: 5px; }
.add-point { margin-top: 10px; }
.dlg-form { display: flex; flex-direction: column; gap: 14px; }
.dlg-label { font-size: 12px; font-weight: 650; color: #aaa294; margin-bottom: 5px; }
.req { color: #e06a8a; }
.dlg-footer { display: flex; justify-content: flex-end; gap: 10px; }
</style>
