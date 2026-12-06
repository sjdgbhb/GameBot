<template>
  <div class="scroll-page">
    <div class="main-head">
      <div>
        <div class="main-title">系统设置</div>
        <div class="main-crumb">控制台全局选项</div>
      </div>
    </div>

    <n-card style="margin-bottom:16px">
      <template #header>
        <div class="gb-card-title">配置备份</div>
        <div class="gb-card-sub">导出全部任务与账号配置，用于迁移或备份</div>
      </template>
      <div class="form-row">
        <div class="f-label">导出配置</div>
        <div class="f-ctrl"><n-button size="small">导出到文件…</n-button></div>
        <div class="f-hint">打包全部任务、账号与英雄覆盖配置为单个文件</div>
      </div>
      <div class="form-row">
        <div class="f-label">导入配置</div>
        <div class="f-ctrl"><n-button size="small">从文件导入…</n-button></div>
        <div class="f-hint">导入前会自动备份当前配置</div>
      </div>
    </n-card>

    <n-card style="margin-bottom:16px">
      <template #header>
        <div class="gb-card-title">运行缓存</div>
        <div class="gb-card-sub">多开窗口认领信息可安全重建；清理不影响账号、方案与路线数据库</div>
      </template>
      <div class="form-row">
        <div class="f-label">窗口认领缓存</div>
        <div class="f-ctrl">
          <n-button size="small" type="warning" :loading="clearingCache" @click="confirmClearClaimCache">清理缓存…</n-button>
        </div>
        <div class="f-hint">认领异常或切换账号后使用；请先停止所有脚本</div>
      </div>
    </n-card>

    <n-card>
      <template #header>
        <div class="gb-card-title">界面</div>
      </template>
      <div class="form-row">
        <div class="f-label">启动时检查更新</div>
        <div class="f-ctrl">
          <div class="switch-wrap">
            <n-switch v-model:value="checkUpdate" size="medium" />
            <span class="switch-lbl">{{ checkUpdate ? '已开启' : '已关闭' }}</span>
          </div>
        </div>
        <div class="f-hint">有新版本时在标题栏提示</div>
      </div>
      <div class="form-row">
        <div class="f-label">任务结束提示音</div>
        <div class="f-ctrl">
          <div class="switch-wrap">
            <n-switch v-model:value="soundOn" size="medium" />
            <span class="switch-lbl">{{ soundOn ? '已开启' : '已关闭' }}</span>
          </div>
        </div>
        <div class="f-hint">任务运行结束时播放提示音</div>
      </div>
    </n-card>
  </div>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import { NCard, NButton, NSwitch, useDialog, useMessage } from 'naive-ui'
import { api } from '../api'

const checkUpdate = ref(true)
const soundOn = ref(false)
const clearingCache = ref(false)
const dialog = useDialog()
const message = useMessage()

function confirmClearClaimCache() {
  dialog.warning({
    title: '清理窗口认领缓存',
    content: '将删除本机窗口认领注册表缓存，正在运行的脚本可能重新识别窗口归属。请确认所有脚本已停止；账号、方案与路线数据库不会受影响。',
    positiveText: '确认清理',
    negativeText: '取消',
    onPositiveClick: async () => {
      clearingCache.value = true
      try {
        const r = await api.clearClaimCache()
        message.success(r.count > 0 ? `窗口认领缓存已清理（删除 ${r.count} 个文件）` : '窗口认领缓存已是空的')
      } catch (e: any) {
        message.error(e?.message || '清理窗口认领缓存失败')
      } finally {
        clearingCache.value = false
      }
    },
  })
}
</script>

<style scoped>
.switch-wrap { display: flex; align-items: center; }
.switch-lbl { font-size: 12px; color: #b0a99c; margin-left: 10px; }
</style>
