<template>
  <n-config-provider :theme="darkTheme" :theme-overrides="themeOverrides" :locale="zhCN" :date-locale="dateZhCN">
    <n-message-provider>
    <n-dialog-provider>
      <div class="app-shell">
        <SideBar v-if="!isLabPage" />
        <main class="app-main">
          <router-view />
        </main>
      </div>
    </n-dialog-provider>
    </n-message-provider>
  </n-config-provider>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import { NConfigProvider, NMessageProvider, NDialogProvider, darkTheme, zhCN, dateZhCN } from 'naive-ui'
import { themeOverrides } from './theme'
import SideBar from './components/SideBar.vue'
import { useMockStore } from './store/mock'

const route = useRoute()
const isLabPage = computed(() => route.name === 'sidebar-lab')
const store = useMockStore()
let processTimer = 0
onMounted(() => {
  store.refreshProcesses()
  processTimer = window.setInterval(() => store.refreshProcesses(), 5000)
})
onBeforeUnmount(() => window.clearInterval(processTimer))
</script>
