<template>
  <!-- 变体对比页共用侧栏骨架：logo、主导航、搜索框、底部新建按钮与原 SideBar 一致，
       方案树区域通过默认插槽由各变体填充 -->
  <aside class="lab-sidebar">
    <div class="brand">
      <div class="brand-mark">G</div>
      <div>
        <div class="brand-name">GameBot 控制台</div>
        <div class="brand-sub">九种兵器2 · 自动化</div>
      </div>
    </div>

    <nav class="nav">
      <div class="nav-item active">
        <n-icon class="nav-ico" :size="17"><GridOutline /></n-icon>
        方案
      </div>
      <div class="nav-item">
        <n-icon class="nav-ico" :size="17"><PeopleOutline /></n-icon>
        账号管理
      </div>
      <div class="nav-item">
        <n-icon class="nav-ico" :size="17"><HelpCircleOutline /></n-icon>
        使用说明
      </div>
      <div class="nav-item">
        <n-icon class="nav-ico" :size="17"><SettingsOutline /></n-icon>
        系统设置
      </div>
    </nav>

    <div class="plan-pane">
      <div class="search-box">
        <n-input placeholder="搜索方案…" size="medium" clearable>
          <template #prefix>
            <n-icon :size="15"><SearchOutline /></n-icon>
          </template>
        </n-input>
      </div>

      <div class="plan-list">
        <slot />
      </div>

      <div class="sidebar-footer">
        <button class="btn-new">
          <n-icon :size="14" style="vertical-align:-2px;margin-right:4px"><AddOutline /></n-icon>新建方案
        </button>
      </div>
    </div>
  </aside>
</template>

<script setup lang="ts">
import { NIcon, NInput } from 'naive-ui'
import {
  GridOutline,
  PeopleOutline,
  HelpCircleOutline,
  SettingsOutline,
  SearchOutline,
  AddOutline
} from '@vicons/ionicons5'
</script>

<style scoped>
.lab-sidebar {
  width: 250px;
  flex: none;
  background: #1b1b19;
  border-right: 1px solid rgba(255, 255, 255, 0.05);
  display: flex;
  flex-direction: column;
  height: 100%;
}

/* logo 区 */
.brand { padding: 16px 18px 12px; display: flex; align-items: center; gap: 10px; }
.brand-mark {
  width: 26px; height: 26px; border-radius: 7px; flex: none;
  background: linear-gradient(135deg, #e8a33d, #4f6ddb);
  display: flex; align-items: center; justify-content: center;
  font-size: 13px; font-weight: 700; color: #fff;
}
.brand-name { font-size: 14px; font-weight: 600; letter-spacing: 0.3px; }
.brand-sub { font-size: 11px; color: #7a7468; margin-top: 1px; }

/* 主导航 */
.nav { padding: 2px 10px 10px; border-bottom: 1px solid rgba(255, 255, 255, 0.05); }
.nav-item {
  position: relative;
  display: flex; align-items: center; gap: 11px;
  height: 42px; padding: 0 13px 0 15px;
  border-radius: 7px;
  font-size: 15px; color: #b0a99c;
  cursor: pointer; margin-bottom: 2px;
  transition: background 0.12s;
}
.nav-item:hover { background: rgba(255, 255, 255, 0.04); color: #eae6dc; }
.nav-item.active { background: rgba(232,163,61, 0.12); color: #eae6dc; font-weight: 600; }
.nav-item.active::before {
  content: ""; position: absolute; left: 0; top: 8px; bottom: 8px; width: 3px;
  background: #e8a33d; border-radius: 0 3px 3px 0;
}
.nav-ico { width: 22px; flex: none; display: flex; align-items: center; justify-content: center; color: #7a7468; }
.nav-item.active .nav-ico { color: #e8a33d; }

/* 方案面板 */
.plan-pane { flex: 1; display: flex; flex-direction: column; min-height: 0; }
.search-box { margin: 12px 14px 10px; }
.plan-list { flex: 1; overflow-y: auto; padding: 0 10px 10px; }

.sidebar-footer { padding: 12px 14px; border-top: 1px solid rgba(255, 255, 255, 0.05); }
.btn-new {
  width: 100%; height: 38px;
  background: transparent;
  border: 1.5px dashed rgba(255, 255, 255, 0.15);
  border-radius: 7px;
  color: #b0a99c; font-size: 13.5px; cursor: pointer;
  transition: all 0.15s; font-family: inherit;
}
.btn-new:hover { border-color: rgba(232,163,61, 0.35); color: #e8a33d; background: rgba(232,163,61, 0.12); }
</style>
