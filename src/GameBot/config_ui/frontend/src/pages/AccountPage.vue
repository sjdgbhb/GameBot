<template>
  <div class="scroll-page">
    <div class="main-head">
      <div>
        <div class="main-title">账号管理</div>
        <div class="main-crumb">KK 平台游戏账号，多开时每个账号独立窗口与配置</div>
      </div>
      <div class="head-actions">
        <n-button type="primary">
          <template #icon><n-icon :size="14"><AddOutline /></n-icon></template>
          新增账号
        </n-button>
      </div>
    </div>

    <n-card style="margin-bottom:16px">
      <template #header>
        <div class="gb-card-title">已登记账号</div>
        <div class="gb-card-sub">共 {{ store.accounts.length }} 个账号 · 浮窗 Y 偏移用于多开时错开悬浮控制条</div>
      </template>
      <n-table size="small" :single-line="false" :bordered="false">
        <thead>
          <tr>
            <th>昵称</th>
            <th style="width:110px">浮窗 Y 偏移</th>
            <th style="width:100px">状态</th>
            <th>备注</th>
            <th style="width:130px">操作</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="acc in store.accounts" :key="acc.nickname">
            <td class="td-first">{{ acc.nickname }}</td>
            <td class="mono">{{ acc.floatY }}</td>
            <td>
              <n-tag v-if="acc.running" size="small" type="success" :bordered="false" class="tag-running">运行中</n-tag>
              <n-tag v-else size="small" :bordered="false">空闲</n-tag>
            </td>
            <td>{{ acc.note }}</td>
            <td>
              <n-button size="tiny" tertiary style="margin-right:6px">编辑</n-button>
              <n-button size="tiny" tertiary>删除</n-button>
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
  </div>
</template>

<script setup lang="ts">
import { NCard, NButton, NIcon, NTable, NTag, NAlert } from 'naive-ui'
import { AddOutline } from '@vicons/ionicons5'
import { useMockStore } from '../store/mock'

const store = useMockStore()
</script>

<style scoped>
.td-first { color: #eae6dc; }
.tag-running { background: rgba(76,195,138,.12) !important; color: #4cc38a !important; }
.multi-alert {
  background: rgba(232,163,61,.12);
  border-left: 3px solid rgba(232,163,61,.35);
  border-radius: 0 7px 7px 0;
  font-size: 12.5px;
}
</style>
