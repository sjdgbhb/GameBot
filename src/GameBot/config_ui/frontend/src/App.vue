<template>
  <n-config-provider :theme="darkTheme" :theme-overrides="themeOverrides" :locale="zhCN" :date-locale="dateZhCN">
    <n-message-provider>
      <div class="app-shell">
        <SideBar v-if="!isLabPage" />
        <main class="app-main">
          <router-view />
        </main>
      </div>
    </n-message-provider>
  </n-config-provider>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import { NConfigProvider, NMessageProvider, darkTheme, zhCN, dateZhCN } from 'naive-ui'
import { themeOverrides } from './theme'
import SideBar from './components/SideBar.vue'

const route = useRoute()
const isLabPage = computed(() => route.name === 'sidebar-lab')
</script>
