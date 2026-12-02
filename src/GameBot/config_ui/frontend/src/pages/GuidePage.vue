<template>
  <div class="scroll-page">
    <div class="main-head">
      <div>
        <div class="main-title">使用说明</div>
        <div class="main-crumb">快速上手与常见问题</div>
      </div>
    </div>

    <n-card style="margin-bottom:16px">
      <template #header>
        <div class="gb-card-title">快速开始</div>
        <div class="gb-card-sub">三步跑起你的第一个任务</div>
      </template>
      <ul class="step-list">
        <li><span class="step-num">1</span>在「账号管理」中登记你的 KK 平台昵称，并用该账号在 KK 上创建好密码房，停留在房间内。</li>
        <li><span class="step-num">2</span>回到「任务」页，新建或选择一个任务，确认账号、英雄与物品栏配置无误。</li>
        <li><span class="step-num">3</span>点击右上角「▶ 启动」，浮窗出现后按 NumPad+ 开始运行，NumPad- 随时停止。</li>
      </ul>
    </n-card>

    <n-card>
      <template #header>
        <div class="gb-card-title">多开注意事项</div>
      </template>
      <p class="guide-p">同一台机器跑多个账号时，每个任务必须绑定不同的游戏账号，且各账号的浮窗 Y 偏移要错开，避免悬浮控制条重叠。</p>
      <n-alert type="warning" :bordered="false" class="warn-alert">
        浮窗停止键 NumPad- 是全局热键，两个脚本同时按会一起停止；需要单独停止某个实例时，请点该实例浮窗上的 ✕ 按钮。
      </n-alert>
      <p class="guide-p" style="margin-top:10px">更多细节请参阅随包附带的《版本更新说明.txt》与项目文档。</p>
    </n-card>
  </div>
</template>

<script setup lang="ts">
import { NCard, NAlert } from 'naive-ui'
</script>

<style scoped>
.guide-p { font-size: 13px; color: #b0a99c; line-height: 1.8; margin-bottom: 10px; }
.step-list { list-style: none; margin: 6px 0 4px; }
.step-list li {
  display: flex; gap: 10px; align-items: flex-start;
  font-size: 13px; color: #b0a99c; line-height: 1.7;
  margin-bottom: 8px;
}
.step-num {
  width: 19px; height: 19px; border-radius: 50%; flex: none;
  background: rgba(232,163,61,.12); color: #e8a33d;
  font-size: 11px; font-weight: 700;
  display: flex; align-items: center; justify-content: center;
  margin-top: 2px;
}
.warn-alert { border-radius: 7px; font-size: 12.5px; }
</style>
