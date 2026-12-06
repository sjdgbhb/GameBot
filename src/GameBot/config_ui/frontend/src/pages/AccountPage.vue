<template>
  <div class="scroll-page">
    <div class="main-head">
      <div>
        <div class="main-title">账号管理</div>
        <div class="main-crumb">KK 平台游戏账号，多开时每个账号独立窗口与配置</div>
      </div>
      <div class="head-actions">
        <n-button type="primary" @click="openAdd">
          <template #icon><n-icon :size="14"><AddOutline /></n-icon></template>
          新增账号
        </n-button>
      </div>
    </div>

    <n-card style="margin-bottom:16px">
      <template #header>
        <div class="gb-card-title">已登记账号</div>
        <div class="gb-card-sub">共 {{ store.accounts.length }} 个账号 · 浮窗 X/Y 为屏幕绝对坐标，用于多开时错开悬浮控制条</div>
      </template>
      <n-table size="small" :single-line="false" :bordered="false">
        <thead>
          <tr>
            <th>昵称</th>
            <th style="width:80px">浮窗 X</th>
            <th style="width:80px">浮窗 Y</th>
            <th style="width:100px">状态</th>
            <th>备注</th>
            <th style="width:130px">操作</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="acc in store.accounts" :key="acc.nickname">
            <td class="td-first">
              {{ acc.nickname }}
              <n-tag v-if="isProtectedAccount(acc.nickname)" size="tiny" type="warning" :bordered="false" class="tag-readonly">只读</n-tag>
            </td>
            <td class="mono">{{ acc.floatX }}</td>
            <td class="mono">{{ acc.floatY }}</td>
            <td>
              <n-tag v-if="acc.running" size="small" type="success" :bordered="false" class="tag-running">运行中</n-tag>
              <n-tag v-else size="small" :bordered="false">空闲</n-tag>
            </td>
            <td>{{ acc.note }}</td>
            <td>
              <n-button size="tiny" tertiary style="margin-right:6px" :disabled="isProtectedAccount(acc.nickname)" @click="openEdit(acc)">编辑</n-button>
              <n-popconfirm positive-text="删除" negative-text="取消" :positive-button-props="{ type: 'error' }" @positive-click="doDelete(acc)">
                <template #trigger>
                  <n-tooltip trigger="hover" :disabled="!acc.running">
                    <template #trigger>
                      <span class="btn-tooltip-wrap"><n-button size="tiny" type="error" quaternary :disabled="acc.running || isProtectedAccount(acc.nickname)">删除</n-button></span>
                    </template>
                    {{ isProtectedAccount(acc.nickname) ? '真实用户账号已冻结为只读' : acc.running ? '账号下有任务运行中，请先停止再删除' : '删除账号及其名下全部方案与补丁' }}
                  </n-tooltip>
                </template>
                删除账号「{{ acc.nickname }}」？其名下全部方案与补丁将一并删除
              </n-popconfirm>
            </td>
          </tr>
        </tbody>
      </n-table>
    </n-card>

    <n-card>
      <template #header>
        <div class="gb-card-title">多开说明</div>
      </template>
      <n-alert type="info" :bordered="false" class="multi-alert">
        多开场景下请确保各 KK 客户端未使用过「切换账号」功能；切换过账号须重启该客户端，否则脚本会错认窗口归属。
      </n-alert>
    </n-card>
    <n-modal v-model:show="showDlg" preset="card" :title="editing ? '编辑账号' : '新增账号'" style="width:420px" :bordered="false">
      <div class="dlg-form">
        <div class="dlg-row">
          <div class="dlg-label">昵称<span class="req">*</span></div>
          <n-input v-model:value="form.nickname" :disabled="!!editing" placeholder="KK 平台昵称" />
        </div>
        <div class="dlg-xy">
          <div class="dlg-row">
            <div class="dlg-label">浮窗 X</div>
            <n-input-number v-model:value="form.floatX" :min="0" :max="10000" style="width:100%" />
          </div>
          <div class="dlg-row">
            <div class="dlg-label">浮窗 Y</div>
            <n-input-number v-model:value="form.floatY" :min="0" :max="10000" style="width:100%" />
          </div>
        </div>
        <div class="dlg-row">
          <div class="dlg-label">备注</div>
          <n-input v-model:value="form.note" placeholder="选填" />
        </div>
      </div>
      <template #footer>
        <div class="dlg-footer">
          <n-button @click="showDlg = false">取消</n-button>
          <n-button type="primary" :disabled="!form.nickname.trim()" @click="doSave">确定</n-button>
        </div>
      </template>
    </n-modal>
  </div>
</template>

<script setup lang="ts">
import { reactive, ref } from 'vue'
import { NCard, NButton, NIcon, NTable, NTag, NAlert, NModal, NInput, NInputNumber, NPopconfirm, NTooltip, useMessage } from 'naive-ui'
import { AddOutline } from '@vicons/ionicons5'
import { useMockStore, isProtectedAccount } from '../store/mock'

const store = useMockStore()
const message = useMessage()

const showDlg = ref(false)
const editing = ref<string | null>(null)
const form = reactive({ nickname: '', floatX: 0, floatY: 100, note: '' })
function defaultFloatX() {
  return Math.max(0, (window.screen?.width || 1920) - 320)
}

function openAdd() {
  editing.value = null
  form.nickname = ''; form.floatX = defaultFloatX(); form.floatY = 100; form.note = ''
  showDlg.value = true
}
function openEdit(acc: any) {
  if (isProtectedAccount(acc.nickname)) return
  editing.value = acc.nickname
  form.nickname = acc.nickname; form.floatX = acc.floatX; form.floatY = acc.floatY; form.note = acc.note
  showDlg.value = true
}
async function doSave() {
  try {
    if (editing.value) {
      await store.updateAccount(editing.value, { floatX: form.floatX, floatY: form.floatY, note: form.note })
    } else {
      await store.addAccount({ nickname: form.nickname.trim(), floatX: form.floatX, floatY: form.floatY, note: form.note })
    }
    showDlg.value = false
    message.success('已保存')
  } catch (e: any) {
    message.error('保存失败：' + (e?.message ?? e))
  }
}
async function doDelete(acc: any) {
  if (isProtectedAccount(acc.nickname)) return
  try {
    await store.removeAccount(acc.nickname)
    message.success('已删除')
  } catch (e: any) {
    message.error('删除失败：' + (e?.message ?? e))
  }
}
</script>

<style scoped>
.td-first { color: #eae6dc; }
.btn-tooltip-wrap { display: inline-flex; }
.tag-running { background: rgba(76,195,138,.12) !important; color: #4cc38a !important; }
.tag-readonly { margin-left: 6px; vertical-align: 1px; }
.dlg-form { display: flex; flex-direction: column; gap: 16px; }
.dlg-xy { display: flex; gap: 12px; }
.dlg-label { font-size: 13px; font-weight: 600; color: #d2d7e0; margin-bottom: 6px; }
.req { color: #e06a8a; margin-left: 3px; }
.dlg-footer { display: flex; justify-content: flex-end; gap: 10px; }
.multi-alert {
  background: rgba(232,163,61,.12);
  border-left: 3px solid rgba(232,163,61,.35);
  border-radius: 0 7px 7px 0;
  font-size: 12.5px;
}
</style>
