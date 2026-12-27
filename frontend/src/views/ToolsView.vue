<script setup>
// 工具页汇总导图与记账入口。
import { computed, onMounted, shallowRef } from 'vue'
import { RouterLink } from 'vue-router'
import { api } from '../api'
import { today } from '../utils/dates'
import AppIcon from '../components/AppIcon.vue'
import PageHeading from '../components/PageHeading.vue'

const dashboard = shallowRef(null)
onMounted(() => {
  api.get('/api/dashboard').then(data => { dashboard.value = data }).catch(() => {
    // 统计暂不可用时，工具入口仍可使用。
    dashboard.value = null
  })
})
const activity = computed(() => {
  const date = today()
  return dashboard.value?.heatmap?.find(day => day.date === date)?.count
})
const tools = computed(() => {
  const counts = dashboard.value?.counts
  const balance = dashboard.value?.month_bill?.balance
  return [
    { icon: 'flashcards', to: '/flashcards', title: '复习闪卡', detail: counts?.due_flashcards == null ? '—' : '到期闪卡 ' + counts.due_flashcards + ' 张' },
    { icon: 'mindmap', to: '/mindmaps', title: '思维导图', detail: counts?.mindmaps == null ? '—' : '导图 ' + counts.mindmaps + ' 张' },
    { icon: 'graph', to: '/graph', title: '知识图谱', detail: '探索笔记间的双链' },
    { icon: 'bills', to: '/bills', title: '轻记账', detail: balance == null ? '—' : '本月结余 ¥' + balance.toFixed(2) },
  ]
})
</script>
<template>
  <section class="zh-module p-4 tools-page">
    <PageHeading title="个人工具" caption="整理思路，记录生活。" icon="tools" tone="peach" />
    <div class="tool-grid">
      <RouterLink to="/dashboard" class="zh-card tool-overview">
        <h2><AppIcon name="dashboard" />概览<AppIcon name="chevronRight" /></h2>
        <div class="tool-stats">
          <span>未完成待办<strong>{{ dashboard?.counts?.open_todos ?? '—' }}</strong></span>
          <span>今日活跃<strong>{{ activity ?? '—' }}</strong></span>
        </div>
      </RouterLink>
      <RouterLink v-for="tool in tools" :key="tool.icon" :to="tool.to" class="zh-card">
        <div class="tool-symbol"><AppIcon :name="tool.icon" /><AppIcon name="chevronRight" /></div>
        <h2>{{ tool.title }}</h2>
        <span>{{ tool.detail }}</span>
      </RouterLink>
    </div>
  </section>
</template>

<style scoped>
.tools-page { container-type:inline-size; }
.tool-grid { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:12px; max-width:860px; }
.tool-grid a { display:grid; align-content:start; gap:6px; padding:clamp(16px,3vw,24px); color:var(--zh-ink-soft); text-decoration:none; font-size:.84rem; overflow-wrap:anywhere; font-variant-numeric:tabular-nums; }
.tool-grid a:hover { border-color:var(--zh-brand); }
.tool-grid h2, .tool-symbol { display:flex; align-items:center; gap:10px; margin:0; font-size:1.05rem; font-weight:650; color:var(--zh-ink); }
.tool-symbol { margin-bottom:8px; }
.zh-app-icon:first-child { padding:8px; width:38px; height:38px; border-radius:12px; color:var(--zh-brand-dark); background:var(--zh-brand-light); }
.zh-app-icon:last-child { margin-left:auto; color:var(--zh-ink-soft); width:18px; }
.tool-grid a:nth-child(2) .zh-app-icon:first-child { background:var(--zh-lilac); }
.tool-grid a:nth-child(3) .zh-app-icon:first-child { background:var(--zh-blue); }
.tool-grid a:nth-child(5) .zh-app-icon:first-child { background:var(--zh-peach-soft); }
.tool-grid .tool-overview { grid-column:1/-1; gap:16px; background:linear-gradient(110deg,var(--zh-glass-strong),var(--zh-brand-light)); }
.tool-overview .zh-app-icon:first-child { background:var(--zh-brand-dark); color:var(--zh-solid); }
.tool-stats { display:grid; grid-template-columns:1fr 1fr; color:var(--zh-ink); }
.tool-stats span + span { border-left:1px solid var(--zh-line); padding-left:20px; }
.tool-stats strong { display:block; font-size:1.65rem; line-height:1.3; margin-top:4px; }
@media (max-width:349px) { .tool-grid { grid-template-columns:1fr; } }
@container (max-width:20rem) { .tool-grid { grid-template-columns:1fr; } }
</style>
