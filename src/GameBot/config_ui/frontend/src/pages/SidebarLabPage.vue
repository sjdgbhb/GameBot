<template>
  <!-- 侧栏变体对比实验室：横向并排渲染三个完整侧栏变体 -->
  <div class="lab-page">
    <div class="lab-col" v-for="v in variants" :key="v.name">
      <div class="lab-title">
        <span class="lab-badge">{{ v.name }}</span>
        <span class="lab-desc">{{ v.desc }}</span>
      </div>
      <div class="lab-frame">
        <component :is="v.comp" />
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import SidebarVariantA from '../components/lab/SidebarVariantA.vue'
import SidebarVariantB from '../components/lab/SidebarVariantB.vue'
import SidebarVariantC from '../components/lab/SidebarVariantC.vue'

const variants = [
  { name: '变体 A · VSCode 风', desc: '小字组头 + 实体方案卡 + 运行药丸', comp: SidebarVariantA },
  { name: '变体 B · 英雄标签风', desc: '紧凑卡片 + 英雄彩色 chip + 组间细线', comp: SidebarVariantB },
  { name: '变体 C · 极简线框风', desc: '缩进竖线 + 纯文字行 + 留白分隔', comp: SidebarVariantC }
]
</script>

<style scoped>
.lab-page {
  display: flex;
  gap: 28px;
  padding: 20px 24px;
  height: 100%;
  box-sizing: border-box;
  background: #151514;
  overflow-x: auto;
}
.lab-col { display: flex; flex-direction: column; flex: none; align-items: flex-start; }
.lab-title {
  display: flex; align-items: baseline; gap: 8px;
  margin-bottom: 10px;
}
.lab-badge { font-size: 14px; font-weight: 700; color: #eae6dc; }
.lab-desc { font-size: 12px; color: #7a7468; }
.lab-frame {
  width: 250px;
  height: 760px;
  border: 1px solid rgba(255, 255, 255, 0.08);
  border-radius: 10px;
  overflow: hidden;
  display: flex;
}
</style>
