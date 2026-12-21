<script setup>
// 看板展示今日课程、复习与待办焦点。
import {computed,onMounted,ref,shallowRef} from 'vue'
import {api} from '../api'
import AppIcon from '../components/AppIcon.vue'
import PageHeading from '../components/PageHeading.vue'
import DashboardHeatmap from '../components/DashboardHeatmap.vue'
import {ClassroomCore as core,PersonalTimetable as timetable} from '../study/service'
import {today} from '../utils/dates'

const data=shallowRef(null), study=shallowRef(null), error=ref(''), studyError=ref('')
const number=new Intl.NumberFormat('zh-CN')
const money=new Intl.NumberFormat('zh-CN',{style:'currency',currency:'CNY'})
const metrics=[
  ['notes','笔记','notes'],['characters','笔记字数','notes'],['open_todos','未完成待办','todos'],
  ['overdue_todos','逾期待办','todos'],['due_flashcards','到期闪卡','flashcards'],['mindmaps','思维导图','mindmaps'],
]
const courses=computed(() => {
  const table=study.value?.timetable
  if(!table) return []
  const date=core.chinaToday(), week=timetable.weekForDate(table,date)
  if(week<1 || week>table.maxWeek) return []
  const day=new Date(date+'T00:00:00Z').getUTCDay() || 7
  return timetable.coursesForWeek(table,week).filter(row => row.meeting.day===day)
})
const courseTime=meeting => core.clock(core.PERIODS[meeting.startPeriod-1][0])+'–'+core.clock(core.PERIODS[meeting.endPeriod-1][1])

onMounted(() => {
  api.get('/api/dashboard').then(value => {data.value=value}).catch(e => {error.value=e.message})
  api.get('/api/study').then(value => {study.value=value}).catch(e => {studyError.value=e.message})
})
</script>

<template>
  <section class="zh-module p-4 dashboard-page">
    <PageHeading title="概览" icon="dashboard" caption="今日安排与近 90 天足迹。" />
    <p v-if="error" class="alert alert-danger" role="alert">{{ error }}</p>
    <p v-else-if="!data" class="text-muted" role="status">正在加载概览…</p>
    <template v-else>
      <section class="dashboard-focus mb-3" aria-label="今日安排">
        <RouterLink to="/flashcards" class="zh-card focus-action focus-review">
          <span class="focus-label"><AppIcon name="flashcards" />到期闪卡</span>
          <span class="focus-count"><strong>{{ number.format(data.counts.due_flashcards) }}</strong> 张</span>
          <span class="focus-link">去复习<AppIcon name="arrow" /></span>
        </RouterLink>
        <RouterLink to="/todos" class="zh-card focus-action">
          <span class="focus-label"><AppIcon name="todo" />未完成待办</span>
          <span class="focus-count"><strong>{{ number.format(data.counts.open_todos) }}</strong> 项</span>
          <span class="focus-link" :class="{'text-danger':data.counts.overdue_todos}">
            {{ data.counts.overdue_todos ? '其中逾期 '+number.format(data.counts.overdue_todos)+' 项' : '查看待办' }}<AppIcon name="arrow" />
          </span>
        </RouterLink>
        <section class="zh-card dashboard-courses" aria-labelledby="today-heading">
          <div class="d-flex align-items-center justify-content-between flex-wrap gap-2 mb-2">
            <h2 id="today-heading" class="focus-label"><AppIcon name="study" />今日课程</h2>
            <RouterLink to="/study" class="small">查看课表</RouterLink>
          </div>
          <p v-if="studyError" class="alert alert-danger mb-0" role="alert">{{ studyError }}</p>
          <p v-else-if="!study" class="small text-muted mb-0" role="status">正在加载课表…</p>
          <p v-else-if="!study.timetable" class="text-muted mb-0">尚未导入课表。</p>
          <p v-else-if="!courses.length" class="text-muted mb-0">今日无已排定课程。</p>
          <ul v-else class="list-unstyled mb-0">
            <li v-for="{course,meeting} in courses" :key="course.key+':'+meeting.key" class="course-row">
              <strong class="d-block text-break">{{ course.name }}</strong>
              <small class="text-muted">{{ courseTime(meeting) }} · {{ meeting.location || '地点待补充' }}</small>
            </li>
          </ul>
        </section>
      </section>
      <div class="zh-card dashboard-metrics mb-3" role="group" aria-label="工作台统计">
        <RouterLink v-for="[key,label,route] in metrics" :key="key" :to="{name:route}" class="dashboard-metric">
          <span class="small text-muted">{{ label }}</span>
          <strong class="dashboard-value">{{ number.format(data.counts[key]) }}</strong>
        </RouterLink>
      </div>
      <section class="zh-card p-3 mb-3" aria-labelledby="activity-heading">
        <h2 id="activity-heading" class="h5 mb-1">近 90 天活动</h2>
        <p class="small text-muted mb-1">按北京时间统计笔记最近更新、待办创建和每张闪卡最近一次复习。待办完成日期未记录。</p>
        <DashboardHeatmap :days="data.heatmap" />
      </section>
      <div class="dashboard-details">
        <section class="zh-card p-3" aria-labelledby="recent-heading">
          <h2 id="recent-heading" class="h5">最近笔记</h2>
          <p v-if="!data.recent_notes.length" class="text-muted mb-0">还没有笔记。</p>
          <ul v-else class="list-unstyled mb-0">
            <li v-for="note in data.recent_notes" :key="note.id" class="border-top py-2 d-flex justify-content-between align-items-start gap-2">
              <RouterLink :to="{name:'notes',query:{id:note.id}}" class="text-break">{{ note.title }}</RouterLink>
              <time class="small text-muted text-nowrap" :datetime="note.updated_at">{{ today(new Date(note.updated_at)) }}</time>
            </li>
          </ul>
        </section>
        <section class="zh-card p-3" aria-labelledby="bill-heading">
          <div class="d-flex align-items-center justify-content-between flex-wrap gap-2 mb-2">
            <h2 id="bill-heading" class="h5 mb-0">本月收支</h2>
            <RouterLink to="/bills" class="small">查看账目</RouterLink>
          </div>
          <dl class="dashboard-bills mb-0">
            <div v-for="[key,label] in [['income','收入'],['expense','支出'],['balance','结余']]" :key="key">
              <dt class="small fw-normal text-muted">{{ label }}</dt><dd class="mb-0 fw-semibold">{{ money.format(data.month_bill[key]) }}</dd>
            </div>
          </dl>
        </section>
      </div>
    </template>
  </section>
</template>

<style scoped>
.dashboard-page { font-variant-numeric:tabular-nums; overflow-wrap:anywhere; }
.dashboard-focus,.dashboard-details { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:12px; }
.dashboard-focus { grid-template-columns:1fr 1fr 1.6fr; }
.dashboard-focus > * { min-width:0; padding:clamp(16px,2vw,24px); }
.focus-action,.dashboard-metric { display:flex; flex-direction:column; color:var(--zh-ink); text-decoration:none; }
.focus-action { gap:8px; }
.focus-review { background:linear-gradient(115deg,var(--zh-glass-strong),var(--zh-brand-light)); }
.focus-label,.focus-link { display:flex; align-items:center; gap:8px; font-size:1rem; font-weight:650; margin:0; }
.focus-label .zh-app-icon { color:var(--zh-brand-dark); width:20px; }
.focus-count { font-size:.9rem; }
.focus-count strong { font-size:2rem; line-height:1.2; }
.focus-review .focus-count strong { color:var(--zh-brand-dark); }
.focus-link { margin-top:auto; font-size:.875rem; color:var(--zh-brand-dark); font-weight:550; }
.focus-link .zh-app-icon { margin-left:auto; width:18px; }
.focus-action:hover { border-color:var(--zh-brand); }
.focus-action:hover .focus-link { text-decoration:underline; }
.course-row { border-left:3px solid var(--zh-brand); padding-left:12px; }
.course-row + .course-row { margin-top:12px; }
.dashboard-metrics { display:grid; grid-template-columns:repeat(6,minmax(0,1fr)); padding:6px; }
.dashboard-metric { align-items:center; padding:10px 4px; gap:2px; border-radius:10px; }
.dashboard-metric:hover,.dashboard-metric:focus-visible { background:var(--zh-brand-light); }
.dashboard-value { font-size:1.25rem; }
.dashboard-bills > div { display:flex; flex-wrap:wrap; justify-content:space-between; gap:4px 12px; padding:5px 0; }
@media (max-width:767.98px) {
  .dashboard-focus { grid-template-columns:repeat(2,minmax(0,1fr)); gap:10px; }
  .dashboard-courses { grid-column:1/-1; }
  .dashboard-metrics { grid-template-columns:repeat(3,minmax(0,1fr)); }
  .dashboard-details { grid-template-columns:minmax(0,1fr); }
}
@media (max-width:359px) {
  .dashboard-focus > * { padding:12px; }
  .focus-label,.focus-link { font-size:.825rem; gap:4px; }
}
</style>
