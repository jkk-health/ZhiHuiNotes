<script setup>
// 学习模块包含课表与教室查询。
import { computed, nextTick, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'
import { onBeforeRouteLeave } from 'vue-router'
import { api } from '../api'
import AppDialog from '../components/AppDialog.vue'
import AppIcon from '../components/AppIcon.vue'
import AppMark from '../components/AppMark.vue'
import { isNative, isPersonal, nativeStore } from '../personal/platform'
import { createStudyState, validateStudyState, readTimetableFile, readClassroomFile, ClassroomCore as core, PersonalTimetable as model, classroomTemplate } from '../study/service'
import { schoolImportSupported, importSchoolTimetable } from '../study/school-import'
import { bundledClassrooms, isBundledClassrooms } from '../study/builtin-classrooms'
import '../assets/study.css'

const clone = value => JSON.parse(JSON.stringify(value))
const workspace = shallowRef(createStudyState()), loaded = ref(false), busy = ref(false), error = ref(''), message = ref('')
const tab = ref('timetable'), calendarMode = ref('today'), dialog = ref(null), timetableInput = ref(null), classroomInput = ref(null), modalElement = ref(null)
const today = ref(core.chinaToday()), week = ref(1), zoom = ref(1), preview = ref(null), acknowledged = ref(false), importMode = ref('sync'), choices = ref({}), editing = ref(null), roomId = ref(null)
const query = ref({ date: today.value, start: '14:05', end: '16:40', mode: 'balanced', building: '', keyword: '', onlyFavorites: false })
const searched = ref(false), days = ['一', '二', '三', '四', '五', '六', '日']
const table = computed(() => workspace.value.timetable), dataset = computed(() => workspace.value.classrooms || bundledClassrooms)
const campus = ref('金明校区')
const usesBundled = computed(() => isBundledClassrooms(dataset.value))
const queryCampus = computed(() => dataset.value.campus === '开封校区' ? campus.value : dataset.value.campus)
const campusRoomCount = computed(() => dataset.value.rooms.filter(room => room.campus === queryCampus.value && core.roomEnabled(room)).length)
const currentWeek = computed(() => table.value ? model.weekForDate(table.value, today.value) : 1)
const inSemester = computed(() => table.value && currentWeek.value >= 1 && currentWeek.value <= table.value.maxWeek)
const currentDay = computed(() => new Date(today.value + 'T00:00:00Z').getUTCDay() || 7)
const weekEntries = computed(() => table.value ? model.coursesForWeek(table.value, week.value) : [])
const todayEntries = computed(() => table.value && inSemester.value ? model.coursesForWeek(table.value, currentWeek.value).filter(row => row.meeting.day === currentDay.value) : [])
const pendingCourses = computed(() => table.value ? table.value.courses.filter(course => course.unscheduled || course.pendingSchedules.length).map(course => model.effectiveCourse(table.value, course)) : [])
const buildings = computed(() => dataset.value ? [...new Set(dataset.value.rooms.filter(room => room.campus === queryCampus.value && core.roomEnabled(room)).map(room => room.building))] : [])
const queryOutcome = computed(() => {
  if (!searched.value || !dataset.value) return { result: null, error: '' }
  try {
    const start = core.minutes(query.value.start), end = core.minutes(query.value.end)
    if (start < 480 || end > 1300) throw Error('请选择 08:00—21:40 内的自习时间。')
    return { result: core.recommend(dataset.value, { ...query.value, campus: queryCampus.value, favorites: workspace.value.favorites }), error: '' }
  } catch (failure) { return { result: null, error: failure.message } }
})
const selectedRoom = computed(() => dataset.value?.rooms.find(room => room.id === roomId.value) || null)
const selectedSchedule = computed(() => {
  if (!selectedRoom.value) return null
  try {
    const info = core.dateInfo(query.value.date), start = core.minutes(query.value.start), end = core.minutes(query.value.end)
    if (info.week < 1 || info.week > dataset.value.maxWeek || start >= end) return null
    const events = core.dayEvents(selectedRoom.value, info.week, info.day)
    return { busy: core.mergeIntervals(events), free: core.freeIntervals(events), occupied: events.some(event => event.start < end && event.end > start), week: info.week }
  } catch { return null }
})
const prepared = computed(() => preview.value?.kind === 'timetable' && table.value ? model.prepareSync(table.value, preview.value.result.timetable) : null)
const conflicts = computed(() => importMode.value === 'sync' ? prepared.value?.conflicts || [] : [])
const activeModal = computed(() => Boolean(preview.value || editing.value || selectedRoom.value))
const weekDates = computed(() => {
  if (!table.value) return []
  const start = Date.parse(table.value.firstMonday + 'T00:00:00Z') + (week.value - 1) * 604800000
  return days.map((_, day) => new Date(start + day * 86400000).toISOString().slice(0, 10))
})
// Courses sharing a period are placed side by side, rather than covering one another.
const positionedEntries = computed(() => {
  const result = []
  for (let day = 1; day <= 7; day++) {
    const entries = weekEntries.value.filter(row => row.meeting.day === day).sort((a, b) => a.meeting.startPeriod - b.meeting.startPeriod || a.meeting.endPeriod - b.meeting.endPeriod)
    let group = [], end = 0
    const flush = () => {
      const lanes = []
      for (const row of group) {
        let lane = lanes.findIndex(last => last < row.meeting.startPeriod)
        if (lane < 0) lane = lanes.length
        lanes[lane] = row.meeting.endPeriod; row.lane = lane
      }
      result.push(...group.map(row => ({ ...row, lanes: lanes.length }))); group = []
    }
    for (const row of entries) {
      if (group.length && row.meeting.startPeriod > end) flush()
      if (!group.length) end = 0
      group.push({ ...row }); end = Math.max(end, row.meeting.endPeriod)
    }
    flush()
  }
  return result
})
function courseStyle(row) {
  return { gridColumn: row.meeting.day + 1, gridRow: `${row.meeting.startPeriod + 1} / ${row.meeting.endPeriod + 2}`, width: `calc(${100 / row.lanes}% - 4px)`, marginLeft: `calc(${row.lane * 100 / row.lanes}% + 2px)` }
}
const periodTime = meeting => `${core.clock(core.PERIODS[meeting.startPeriod - 1][0])}—${core.clock(core.PERIODS[meeting.endPeriod - 1][1])}`
const meetingLabel = row => `${row.course.name}，周${days[row.meeting.day - 1]}，第 ${row.meeting.startPeriod}—${row.meeting.endPeriod} 节，${row.meeting.location || '地点待补充'}`
const courseSummary = course => !course ? '学校新课表里没有这门课程' : `${course.name}；${course.meetings.map(meeting => `周${days[meeting.day - 1]} ${meeting.startPeriod}—${meeting.endPeriod} 节，${meeting.location || '地点待补充'}，第 ${meeting.weeks.join(',')} 周`).join('；') || '未排定具体时间'}`
const friendlyIssue = issue => ({ unknown_schedule: '安排格式未识别', unknown_week: '教学周待核对', invalid_period_or_location: '节次或地点待核对', missing_total: '文件未声明总门数', no_declared_total: '文件未声明总门数' }[issue.kind] || '课程安排需要核对')
const favorite = id => workspace.value.favorites.includes(id)
const canImportSchool = schoolImportSupported()
let returnFocus, refreshTimer, pinch = null, suppressCourseUntil = 0, alive = true
async function run(work) {
  if (busy.value) return false
  busy.value = true; error.value = ''; message.value = ''
  try { await work(); return true } catch (failure) { error.value = failure.message || '操作失败，请稍后重试。'; return false } finally { busy.value = false }
}
async function saveWorkspace(value) {
  const clean = validateStudyState(value)
  const saved = validateStudyState(await api.put('/api/study', clean))
  if (alive) workspace.value = saved
}
async function load() {
  await run(async () => { workspace.value = validateStudyState(await api.get('/api/study')); week.value = Math.max(1, Math.min(table.value?.maxWeek || 18, currentWeek.value)); loaded.value = true })
}
function chooseFile(kind) { (kind === 'timetable' ? timetableInput : classroomInput).value?.click() }
async function importFromSchool() {
  await run(async () => {
    const result = await importSchoolTimetable()
    if (!alive) return
    if (!result) { message.value = '已取消教务导入，原课表保持不变。'; return }
    preview.value = { kind: 'timetable', result, fileName: '河南大学教务系统 · 本次登录读取' }
    acknowledged.value = false; importMode.value = 'sync'; choices.value = {}
  })
}
async function importFile(event, kind) {
  const file = event.target.files?.[0]; event.target.value = ''
  if (!file) return
  await run(async () => {
    const result = kind === 'timetable' ? await readTimetableFile(file) : await readClassroomFile(file)
    if (kind === 'timetable' && !result.ok) throw Error('没有识别到完整个人课表，请检查学校导出的文件。')
    preview.value = { kind, result, fileName: file.name }; acknowledged.value = false; importMode.value = 'sync'; choices.value = {}
  })
}
async function confirmImport() {
  if (!preview.value || busy.value) return
  if (preview.value.kind === 'timetable' && preview.value.result.issues.length && !acknowledged.value) { error.value = '请先核对待确认的课程安排，并勾选确认。'; return }
  if (conflicts.value.some(conflict => !choices.value[conflict.id])) { error.value = '请为每项同步冲突选择保留修改或采用学校记录。'; return }
  const kind = preview.value.kind
  if ((kind === 'timetable' && table.value && importMode.value === 'replace') || (kind === 'classrooms' && workspace.value.classrooms)) {
    if (!(await dialog.value.open({ title: kind === 'timetable' ? '替换个人课表' : '替换教室课表', message: kind === 'timetable' ? '将替换现有个人课表并清除本地课程修改。确认继续？' : '将替换已有教室课表，不在新数据里的收藏会移除。个人课表不受影响。确认继续？' }))) return
  }
  await run(async () => {
    const next = clone(workspace.value)
    if (kind === 'timetable') next.timetable = table.value && importMode.value === 'sync' ? model.resolveSync(prepared.value, choices.value) : model.replaceWithNewTable(preview.value.result.timetable)
    else {
      next.classrooms = preview.value.result.dataset
      const ids = new Set(next.classrooms.rooms.map(room => room.id)); next.favorites = next.favorites.filter(id => ids.has(id))
    }
    await saveWorkspace(next); preview.value = null
    week.value = Math.max(1, Math.min(table.value?.maxWeek || 18, currentWeek.value))
    if (kind === 'classrooms') { searched.value = false; query.value.building = '' }
    message.value = kind === 'timetable' ? '个人课表已保存。' : '教室课表已保存，可以开始查询。'
  })
}
async function removeData(kind) {
  if (!(await dialog.value.open({ title: kind === 'timetable' ? '删除个人课表' : '删除教室课表', message: kind === 'timetable' ? `删除${isPersonal ? '这台设备' : '当前账号'}上的个人课表和课程修改？教室课表与收藏会保留。` : '恢复安装包内置的教室课表快照并清除教室收藏？个人课表会保留。' }))) return
  await run(async () => {
    const next = clone(workspace.value)
    if (kind === 'timetable') next.timetable = null
    else { next.classrooms = null; next.favorites = []; searched.value = false }
    await saveWorkspace(next); message.value = '已删除所选课表。'
  })
}
async function toggleFavorite(id) {
  await run(async () => { const next = clone(workspace.value); if (!next.classrooms) next.classrooms = clone(dataset.value); next.favorites = favorite(id) ? next.favorites.filter(value => value !== id) : [...next.favorites, id]; await saveWorkspace(next); message.value = favorite(id) ? '已收藏这间教室。' : '已取消收藏。' })
}
function editCourse(course) {
  if (Date.now() < suppressCourseUntil || busy.value) return
  const effective = model.effectiveCourse(table.value, table.value.courses.find(row => row.key === course.key))
  editing.value = { key: course.key, name: effective.name, note: effective.note || '', meetings: effective.meetings.map(meeting => ({ ...clone(meeting), weeksText: meeting.weeks.join(',') })) }
  error.value = ''
}
function parseWeeks(text) {
  const weeks = new Set(), value = text.trim().replace(/[，、]/g, ',').replace(/[－—–~～]/g, '-').replace(/\s/g, '')
  if (!/^\d+(?:-\d+)?(?:,\d+(?:-\d+)?)*$/.test(value)) throw Error('教学周请填写数字、范围或逗号，如 1-8,10,12。')
  for (const part of value.split(',')) {
    const [start, last] = part.split('-').map(Number), end = last ?? start
    if (start < 1 || end > table.value.maxWeek || start > end) throw Error(`教学周必须在 1—${table.value.maxWeek} 内。`)
    for (let current = start; current <= end; current++) weeks.add(current)
  }
  return [...weeks].sort((a, b) => a - b)
}
async function saveCourse() {
  if (!editing.value || busy.value) return
  await run(async () => {
    const form = editing.value, original = table.value.courses.find(course => course.key === form.key), effective = model.effectiveCourse(table.value, original)
    if (!form.name.trim()) throw Error('课程名称不能为空。')
    let nextTable = table.value
    const fields = { name: form.name.trim(), note: form.note }, coursePatch = {}
    for (const [key, value] of Object.entries(fields)) if (value !== (effective[key] || '')) coursePatch[key] = value
    if (Object.keys(coursePatch).length) nextTable = model.applyEdit(nextTable, form.key, null, coursePatch)
    for (const meeting of form.meetings) {
      const base = effective.meetings.find(row => row.key === meeting.key), patch = {}, values = { location: meeting.location, day: Number(meeting.day), weeks: parseWeeks(meeting.weeksText), startPeriod: Number(meeting.startPeriod), endPeriod: Number(meeting.endPeriod) }
      if (values.startPeriod > values.endPeriod) throw Error('结束节次不能早于开始节次。')
      for (const [key, value] of Object.entries(values)) if (JSON.stringify(value) !== JSON.stringify(base[key])) patch[key] = value
      if (Object.keys(patch).length) nextTable = model.applyEdit(nextTable, form.key, meeting.key, patch)
    }
    await saveWorkspace({ ...clone(workspace.value), timetable: nextTable }); editing.value = null; message.value = '课程修改已保存，重新同步时会保护这些修改。'
  })
}
async function restoreCourse() {
  if (!editing.value || !(await dialog.value.open({ title: '恢复学校记录', message: '清除这门课程的本地修改，恢复最近导入的学校记录？学校已移除的本地保留课程会删除。' }))) return
  await run(async () => { await saveWorkspace({ ...clone(workspace.value), timetable: model.restoreCourse(table.value, editing.value.key) }); editing.value = null; message.value = '已恢复最近导入的学校记录。' })
}
async function downloadTemplate() {
  await run(async () => {
    const json = JSON.stringify(classroomTemplate(), null, 2), fileName = '智汇笔记-教室数据示例.json'
    if (isNative) { const result = await nativeStore.exportBackup({ json, fileName }); if (!result.cancelled) message.value = '示例文件已保存；它不代表学校实际课表。' }
    else { const url = URL.createObjectURL(new Blob([json], { type: 'application/json' })), link = document.createElement('a'); link.href = url; link.download = fileName; link.click(); setTimeout(() => URL.revokeObjectURL(url), 1000); message.value = '示例文件已下载。修改为有权使用的真实课表后再导入。' }
  })
}
function setTab(value) { tab.value = value; error.value = ''; message.value = '' }
function tabKey(event) {
  if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) return
  event.preventDefault(); setTab(event.key === 'Home' ? 'timetable' : event.key === 'End' ? 'classrooms' : tab.value === 'timetable' ? 'classrooms' : 'timetable')
  nextTick(() => document.getElementById('study-tab-' + tab.value)?.focus())
}
function changeWeek(value) { week.value = Math.max(1, Math.min(table.value.maxWeek, value)) }
function setZoom(value) { zoom.value = Math.round(Math.max(1, Math.min(1.8, value)) * 100) / 100 }
function pinchStart(event) { if (matchMedia('(max-width: 767px)').matches) return; if (event.touches.length === 2) { event.preventDefault(); pinch = { span: Math.hypot(event.touches[0].clientX - event.touches[1].clientX, event.touches[0].clientY - event.touches[1].clientY), zoom: zoom.value } } }
function pinchMove(event) { if (pinch && event.touches.length === 2) { event.preventDefault(); const span = Math.hypot(event.touches[0].clientX - event.touches[1].clientX, event.touches[0].clientY - event.touches[1].clientY); if (pinch.span > 0) setZoom(pinch.zoom * span / pinch.span) } }
function pinchEnd(event) { if (pinch) suppressCourseUntil = Date.now() + 400; if (event.touches.length < 2) pinch = null }
async function closeModal() {
  if (busy.value) return
  if (editing.value && !(await dialog.value.open({ title: '关闭课程编辑', message: '尚未保存的课程修改将放弃，确认关闭？' }))) return
  preview.value = null; editing.value = null; roomId.value = null; error.value = ''
}
function modalKey(event) {
  if (event.key === 'Escape') { event.preventDefault(); closeModal() }
  if (event.key !== 'Tab') return
  const nodes = [...modalElement.value.querySelectorAll('button:not(:disabled),a[href],input:not(:disabled),select:not(:disabled),textarea:not(:disabled),[tabindex="0"]')].filter(node => node.getClientRects().length)
  if (!nodes.length) { event.preventDefault(); return }
  if (event.shiftKey && (document.activeElement === nodes[0] || document.activeElement === modalElement.value)) { event.preventDefault(); nodes.at(-1).focus() }
  else if (!event.shiftKey && document.activeElement === nodes.at(-1)) { event.preventDefault(); nodes[0].focus() }
}
watch(activeModal, async open => {
  if (open) { returnFocus = document.activeElement; await nextTick(); modalElement.value?.focus() }
  else if (returnFocus?.isConnected) returnFocus.focus({ preventScroll: true })
})
onBeforeRouteLeave(async () => !(preview.value || editing.value) || Boolean(await dialog.value.open({ title: '离开学习页面', message: '导入预览或课程编辑尚未保存。放弃并离开？' })))
onMounted(() => { load(); refreshTimer = setInterval(() => { today.value = core.chinaToday() }, 60000) })
onBeforeUnmount(() => { alive = false; clearInterval(refreshTimer) })
</script>

<template>
  <div class="study-page" :class="{'study-fit-week': table && tab === 'timetable' && calendarMode === 'week'}" :aria-busy="busy">
    <header class="study-heading"><div><h1>把这一周，安排好。</h1><p>课表留在身边，找到适合学习的地方。</p></div><span class="study-brand-mark" aria-hidden="true"><AppMark /></span></header>
    <div class="study-tabs" role="tablist" aria-label="学习功能" @keydown="tabKey">
      <button id="study-tab-timetable" role="tab" :aria-selected="tab === 'timetable'" aria-controls="study-panel-timetable" :tabindex="tab === 'timetable' ? 0 : -1" @click="setTab('timetable')">我的课表</button>
      <button id="study-tab-classrooms" role="tab" :aria-selected="tab === 'classrooms'" aria-controls="study-panel-classrooms" :tabindex="tab === 'classrooms' ? 0 : -1" @click="setTab('classrooms')">找教室</button>
    </div>
    <p v-if="error && !activeModal" class="study-alert study-alert-error" role="alert">{{ error }}</p><p v-if="message" class="study-alert study-alert-success" role="status">{{ message }}</p>
    <div v-if="!loaded" class="study-empty"><p>{{ busy ? '正在读取你的学习空间…' : '学习数据暂时无法读取，已有数据不会被重置。' }}</p><button v-if="!busy" class="study-button" @click="load">重新读取</button></div>
    <section v-else-if="tab === 'timetable'" id="study-panel-timetable" role="tabpanel" aria-labelledby="study-tab-timetable">
      <div v-if="!table" class="study-paper study-empty"><span class="study-empty-symbol" aria-hidden="true"><AppIcon name="study" /></span><h2>先把课表带过来</h2><p><template v-if="canImportSchool">登录河南大学教务，自动读取本学期个人课表，核对后保存。</template><template v-else>在学校教务系统导出本学期个人课表，核对后保存。</template>课程{{ isPersonal ? '保存在这台设备，离线也能查看。' : '保存在当前账号，需要连接笔记服务查看。' }}</p><div class="study-import-actions"><button v-if="canImportSchool" class="study-button study-button-primary" :disabled="busy" @click="importFromSchool">{{ busy ? '正在导入…' : '登录教务导入课表' }}</button><button class="study-button" :class="{ 'study-button-primary': !canImportSchool }" :disabled="busy" @click="chooseFile('timetable')">导入个人课表</button><a v-if="!canImportSchool" class="study-text-button" href="https://xk.henu.edu.cn/cas/login.action" target="_blank" rel="noopener noreferrer">打开河南大学教务</a></div><details class="study-guide"><summary>怎么导出学校课表？</summary><ol><li>进入河南大学教务系统的“个人课表”。</li><li>选择 2026—2027 第一学期，切换为“列表”，导出 .xls。</li><li>在这里选择文件，核对课程数量和未排定安排，确认保存。</li></ol><p v-if="canImportSchool">也可直接点击“登录教务导入课表”，在学校原网页自行登录。程序读取课程后回到这里预览，关闭导入页面时清理本应用的学校会话。</p><p>仅保存课程安排，不保存教务账号密码。个人课表不能用于证明全校教室空闲。</p></details></div>
      <template v-else>
        <div class="study-section-heading"><div><h2>我的课表</h2><p>2026—2027 第一学期 · {{ table.courses.length }} 门课程</p></div><div class="study-import-actions"><button v-if="canImportSchool" class="study-button study-button-small study-button-primary" :disabled="busy" @click="importFromSchool">登录教务同步课表</button><button class="study-button study-button-small" :disabled="busy" @click="chooseFile('timetable')">重新导入个人课表</button></div></div>
        <div class="study-mode-row"><div class="study-segment" role="group" aria-label="课表视图"><button :aria-pressed="calendarMode === 'today'" @click="calendarMode = 'today'">今日课程</button><button :aria-pressed="calendarMode === 'week'" @click="calendarMode = 'week'">本周课表</button></div><span class="study-muted">{{ today }}<template v-if="inSemester"> · 第 {{ currentWeek }} 周</template></span></div>
        <section v-if="calendarMode === 'today'" class="study-paper study-today"><h3>今天 · 星期{{ days[currentDay - 1] }}</h3><p v-if="!inSemester" class="study-muted">今天不在已导入的学期内。切换到本周课表可以查看其他教学周。</p><p v-else-if="!todayEntries.length" class="study-muted study-day-empty">今天没有已排定课程。留一点时间，整理笔记或完成待办。</p><button v-for="row in todayEntries" :key="row.course.key + row.meeting.key" class="study-today-course" :aria-label="meetingLabel(row) + '，点击编辑'" :disabled="busy" @click="editCourse(row.course)"><span class="study-course-time"><b>{{ core.clock(core.PERIODS[row.meeting.startPeriod - 1][0]) }}</b><small>{{ core.clock(core.PERIODS[row.meeting.endPeriod - 1][1]) }}</small></span><span class="study-course-copy"><b>{{ row.course.name }}</b><span>{{ row.meeting.location || '地点待补充' }}</span><small>第 {{ row.meeting.startPeriod }}—{{ row.meeting.endPeriod }} 节</small></span><span aria-hidden="true"><AppIcon name="arrow" /></span></button></section>
        <section v-else class="study-week-area"><div class="study-week-toolbar"><button class="study-button study-button-small" :disabled="week <= 1" aria-label="上一周" @click="changeWeek(week - 1)">←</button><h3>第 {{ week }} 周</h3><button class="study-button study-button-small" :disabled="week >= table.maxWeek" aria-label="下一周" @click="changeWeek(week + 1)">→</button><button class="study-text-button" @click="changeWeek(currentWeek)">回到本周</button><details class="study-week-more"><summary aria-label="课表更多操作">更多</summary><div class="study-week-menu"><p>2026—2027 第一学期 · {{ table.courses.length }} 门课程</p><button v-if="canImportSchool" class="study-button" :disabled="busy" @click="importFromSchool">登录教务同步课表</button><button class="study-button" :disabled="busy" @click="chooseFile('timetable')">重新导入个人课表</button><template v-if="pendingCourses.length"><h4>线上 / 未排定课程</h4><button v-for="course in pendingCourses" :key="course.key" class="study-pending-course" :disabled="busy" @click="editCourse(course)"><b>{{ course.name }}</b><span>{{ course.pendingSchedules.join('；') || '学校未提供具体上课时间' }}</span></button></template><p>最近导入：{{ table.importedAt.slice(0, 10) }} · 本地修改 {{ table.overrides.length }} 项</p><button class="study-text-button study-danger" :disabled="busy" @click="removeData('timetable')">删除个人课表</button></div></details></div><div class="study-zoom"><span>左右滑动 · 双指缩放 · 点课程编辑</span><button aria-label="缩小课表" :disabled="zoom <= 1" @click="setZoom(zoom - .2)">−</button><output aria-label="课表缩放比例">{{ Math.round(zoom * 100) }}%</output><button aria-label="放大课表" :disabled="zoom >= 1.8" @click="setZoom(zoom + .2)">＋</button><button @click="setZoom(1)">重置</button></div><div class="study-week-scroll" tabindex="0" role="region" :aria-label="`第 ${week} 周完整课表，点课程查看详情`" @touchstart="pinchStart" @touchmove="pinchMove" @touchend="pinchEnd" @touchcancel="pinchEnd"><div class="study-week-grid" :style="{ '--study-zoom': zoom }"><span class="study-grid-corner" aria-hidden="true">节次</span><div v-for="(day, index) in days" :key="day" class="study-grid-day" :class="{ 'is-today': weekDates[index] === today }" :style="{ gridColumn: index + 2, gridRow: 1 }">周{{ day }}<small>{{ weekDates[index]?.slice(5).replace('-', '/') }}</small></div><template v-for="(period, index) in core.PERIODS" :key="index"><span class="study-grid-period" :style="{ gridColumn: 1, gridRow: index + 2 }" aria-hidden="true"><b>{{ index + 1 }}</b><small>{{ core.clock(period[0]) }}</small></span><span v-for="day in 7" :key="day" class="study-grid-cell" :style="{ gridColumn: day + 1, gridRow: index + 2 }" aria-hidden="true"></span></template><button v-for="row in positionedEntries" :key="row.course.key + row.meeting.key" class="study-grid-course" :style="courseStyle(row)" :aria-label="meetingLabel(row) + '，点击编辑'" :disabled="busy" @click="editCourse(row.course)"><b>{{ row.course.name }}</b><span>{{ row.meeting.location || '地点待补充' }}</span></button></div></div><p v-if="!weekEntries.length" class="study-muted">这一周没有已排定课程。</p></section>
        <section v-if="pendingCourses.length" class="study-paper study-pending"><h3>线上 / 未排定课程 <span>{{ pendingCourses.length }}</span></h3><p class="study-muted">这些安排保留原文，请以学校课程通知为准。</p><button v-for="course in pendingCourses" :key="course.key" class="study-pending-course" :disabled="busy" @click="editCourse(course)"><b>{{ course.name }}</b><span>{{ course.pendingSchedules.join('；') || '学校未提供具体上课时间' }}</span></button></section>
        <footer class="study-data-footer"><span>最近导入：{{ table.importedAt.slice(0, 10) }} · 本地修改 {{ table.overrides.length }} 项</span><button class="study-text-button study-danger" :disabled="busy" @click="removeData('timetable')">删除个人课表</button></footer>
      </template>
    </section>
    <section v-else id="study-panel-classrooms" role="tabpanel" aria-labelledby="study-tab-classrooms">
      <div v-if="!dataset" class="study-paper study-empty"><span class="study-empty-symbol" aria-hidden="true"><AppIcon name="study" /></span><h2>尚未导入教室课表</h2><p>先导入金明校区的教室课程占用数据，才能按日期和完整自习时段筛选。你的个人课表只覆盖自己的课程。</p><button class="study-button study-button-primary" :disabled="busy" @click="chooseFile('classrooms')">导入教室课表</button><button class="study-text-button" :disabled="busy" @click="downloadTemplate">下载教室数据示例与 JSON 模板</button><p class="study-muted study-caption">支持教室课表 Excel / JSON；示例只用于体验，不代表实际空教室。</p></div>
      <template v-else>
        <div class="study-section-heading"><div><h2>找一个自习的地方</h2><p>{{ queryCampus }} · {{ campusRoomCount }} 间可查询教室</p></div><button class="study-button study-button-small" :disabled="busy" @click="chooseFile('classrooms')">导入教室课表</button></div>
        <p v-if="dataset.demo" class="study-alert study-demo" role="status"><b>示例数据，不代表实际空教室</b><span>请导入有权使用的学校教室课表，再用于实际查询。</span></p>
        <div class="study-source-note"><span>数据来源：{{ dataset.demo ? '原创虚构示例' : usesBundled ? '等你下课 1.2.6 安装包内置快照' : '用户导入的河南大学教室课表' }}</span><span>导出时间：{{ dataset.exportedAt }} · 学期起点：{{ dataset.firstMonday }}</span></div>
        <p v-if="usesBundled" class="study-muted study-caption">内置数据导出于 2026-10-03 21:46，属于学期课表快照；临时调课与开放情况请到场核对。</p><form class="study-paper study-query" @submit.prevent="searched = true"><div class="study-fields"><label v-if="dataset.campus === '开封校区'" class="study-field">校区<select v-model="campus" aria-label="教室校区" @change="query.building = ''; searched = false; roomId = null"><option>金明校区</option><option>明伦校区</option></select></label><label class="study-field">学习日期<input v-model="query.date" type="date" aria-label="学习日期" required /></label><label class="study-field">开始时间<input v-model="query.start" type="time" min="08:00" max="21:39" aria-label="开始时间" required /></label><label class="study-field">结束时间<input v-model="query.end" type="time" min="08:01" max="21:40" aria-label="结束时间" required /></label></div><fieldset class="study-preferences"><legend>选择舒服的楼层</legend><label :class="{ selected: query.mode === 'low' }"><input v-model="query.mode" type="radio" value="low" /><span><b>少爬楼梯</b><small>较低楼层优先</small></span></label><label :class="{ selected: query.mode === 'balanced' }"><input v-model="query.mode" type="radio" value="balanced" /><span><b>中等楼层</b><small>楼栋中间层优先</small></span></label><label :class="{ selected: query.mode === 'high' }"><input v-model="query.mode" type="radio" value="high" /><span><b>较高楼层</b><small>实际人数需到场确认</small></span></label></fieldset><details class="study-filters"><summary>进一步筛选</summary><div class="study-fields"><label class="study-field">教学楼<select v-model="query.building" aria-label="教学楼筛选"><option value="">全部教学楼</option><option v-for="building in buildings" :key="building" :value="building">{{ building }}</option></select></label><label class="study-field">教室名称<input v-model="query.keyword" aria-label="教室名称筛选" maxlength="100" placeholder="例如：5203" /></label><label class="study-check"><input v-model="query.onlyFavorites" type="checkbox" />只看收藏</label></div></details><button class="study-button study-button-primary" :disabled="busy">寻找教室</button><p class="study-muted study-caption">按课表排除与自习时段重叠的课程；无课不等于现场空置。</p></form>
        <p v-if="queryOutcome.error" class="study-alert study-alert-error" role="alert">{{ queryOutcome.error }}</p>
        <section v-if="queryOutcome.result" class="study-results"><header class="study-section-heading"><div><h3>找到 {{ queryOutcome.result.results.length }} 间课表无课教室</h3><p>{{ query.date }} · 第 {{ queryOutcome.result.week }} 周 · {{ query.start }}—{{ query.end }}</p></div></header><p v-if="!queryOutcome.result.results.length" class="study-paper study-day-empty">这个时段没有符合条件的教室。换个时间，或放宽筛选再找找。</p><div class="study-room-list"><article v-for="result in queryOutcome.result.results" :key="result.room.id" class="study-room-card"><button class="study-room-entry" :aria-label="`查看${result.room.name}详情`" @click="roomId = result.room.id"><span class="study-room-number">{{ result.room.code || result.room.name }}</span><span><b>{{ result.room.building }}</b><small>{{ result.room.floor }} 层<template v-if="result.room.capacity"> · {{ result.room.capacity }} 座</template></small><small>连续无课 {{ core.clock(result.availableStart) }}—{{ core.clock(result.availableEnd) }}</small></span><span aria-hidden="true"><AppIcon name="arrow" /></span></button><button class="study-favorite" :aria-pressed="favorite(result.room.id)" :aria-label="`${favorite(result.room.id) ? '取消收藏' : '收藏'}${result.room.name}`" :disabled="busy" @click="toggleFavorite(result.room.id)"><AppIcon name="star" /></button></article></div></section>
        <footer class="study-data-footer"><span>当前收藏 {{ workspace.favorites.length }} 间 · 教室开放、临时活动与现场人数需另行确认</span><button class="study-text-button study-danger" :disabled="busy || !workspace.classrooms" @click="removeData('classrooms')">恢复内置教室课表</button></footer>
      </template>
    </section>
    <input ref="timetableInput" type="file" accept=".xls,.xlsx,.json" aria-label="个人课表文件" class="study-file-input" tabindex="-1" @change="importFile($event, 'timetable')" />
    <input ref="classroomInput" type="file" accept=".xls,.xlsx,.json" aria-label="教室课表文件" class="study-file-input" tabindex="-1" @change="importFile($event, 'classrooms')" />
    <div v-if="activeModal" class="study-modal-mask" @click.self="closeModal">
      <section ref="modalElement" class="study-modal" role="dialog" aria-modal="true" aria-labelledby="study-modal-title" tabindex="-1" @keydown="modalKey">
        <header class="study-modal-heading"><div><h2 id="study-modal-title">{{ preview ? (preview.kind === 'timetable' ? '确认导入个人课表' : '确认导入教室课表') : editing ? '编辑课程' : selectedRoom.name }}</h2></div><button class="study-close" aria-label="关闭学习弹窗" :disabled="busy" @click="closeModal">×</button></header>
        <p v-if="error" class="study-alert study-alert-error" role="alert">{{ error }}</p>
        <template v-if="preview">
          <p class="study-muted study-break">{{ preview.fileName }}</p>
          <template v-if="preview.kind === 'timetable'"><div class="study-import-counts"><b>{{ preview.result.timetable.courses.length }}<small>门课程</small></b><b>{{ preview.result.counts.meetings }}<small>条安排</small></b><b>{{ preview.result.counts.missingLocation }}<small>条地点待补充</small></b></div><p>2026—2027 第一学期 · 核对课程后再保存</p><details class="study-guide"><summary>查看课程名称（{{ preview.result.timetable.courses.length }} 门）</summary><ul><li v-for="course in preview.result.timetable.courses" :key="course.key">{{ course.name }}<span v-if="course.unscheduled || course.pendingSchedules.length" class="study-muted"> · 线上 / 未排定或待核对</span></li></ul></details><label v-if="table" class="study-field">本次导入方式<select v-model="importMode" aria-label="课表导入方式"><option value="sync">同步当前课表，保护本地修改</option><option value="replace">替换另一份课表，清除原修改</option></select></label><div v-if="preview.result.issues.length" class="study-import-issues"><h3>有 {{ preview.result.issues.length }} 项需要核对</h3><p>未识别的安排保留原文，暂不放入周课表。请核对学校原记录。</p><ul><li v-for="(issue, index) in preview.result.issues.slice(0, 30)" :key="index">{{ issue.row ? '第 ' + issue.row + ' 门课程：' : '' }}{{ friendlyIssue(issue) }}</li></ul><p v-if="preview.result.issues.length > 30">其余 {{ preview.result.issues.length - 30 }} 项请在导入后查看线上 / 未排定课程。</p><label class="study-check"><input v-model="acknowledged" type="checkbox" />我已核对课程数量与待确认安排</label></div><div v-if="conflicts.length" class="study-conflicts"><h3>选择怎样处理学校记录变化</h3><fieldset v-for="conflict in conflicts" :key="conflict.id"><legend>{{ conflict.courseName }}</legend><p>{{ { fields: '学校记录和你的本地修改均有变化。', removed: '学校新课表里已没有这门课程。', arrangements: '学校调整或拆分了安排，无法可靠对应旧修改。' }[conflict.kind] }}</p><p class="study-conflict-school study-break">学校新记录：{{ courseSummary(conflict.newCourse) }}</p><p v-for="(override, index) in conflict.overrides" :key="index" class="study-muted study-break">我的修改：{{ Object.entries(override.patch).map(([field, value]) => ({ name: '名称', location: '地点', note: '备注', day: '星期', weeks: '教学周', startPeriod: '开始节次', endPeriod: '结束节次' }[field] || field) + '：' + String(value)).join('；') }}</p><label class="study-check"><input v-model="choices[conflict.id]" type="radio" :name="conflict.id" value="keep" />保留我的修改与安排</label><label class="study-check"><input v-model="choices[conflict.id]" type="radio" :name="conflict.id" value="school" />采用学校记录</label></fieldset></div></template>
          <template v-else><p v-if="preview.result.dataset.demo" class="study-alert study-demo"><b>示例数据，不代表实际空教室</b></p><div class="study-import-counts"><b>{{ preview.result.dataset.rooms.length }}<small>间教室</small></b><b>{{ preview.result.dataset.rooms.reduce((total, room) => total + room.events.length, 0) }}<small>条课程占用</small></b></div><p>导出时间：{{ preview.result.dataset.exportedAt }}</p><p>第一周周一：{{ preview.result.dataset.firstMonday }} · {{ preview.result.dataset.maxWeek }} 个教学周</p><p v-if="preview.result.removedCount" class="study-muted">已排除 {{ preview.result.removedCount }} 间非金明校区或不开放查询的教室。</p><details class="study-guide"><summary>查看教室名单</summary><ul><li v-for="room in preview.result.dataset.rooms" :key="room.id">{{ room.building }} · {{ room.name }} · {{ room.floor }} 层</li></ul></details><p class="study-muted">导入内容仅包含教室和课程占用。请核对学期及数据来源；这里不会自动更新学校课表。</p></template>
          <div class="study-modal-actions"><button class="study-button" :disabled="busy" @click="closeModal">取消导入</button><button class="study-button study-button-primary" :disabled="busy || (preview.kind === 'timetable' && preview.result.issues.length > 0 && !acknowledged)" @click="confirmImport">{{ busy ? '保存中…' : preview.kind === 'timetable' ? '确认保存课表' : '确认导入教室课表' }}</button></div>
        </template>
        <form v-else-if="editing" class="study-course-form" @submit.prevent="saveCourse"><p class="study-muted">修改{{ isPersonal ? '仅保存在本机' : '保存到当前账号' }}，重新同步时会提示学校记录与本地修改的冲突。</p><label class="study-field">课程名称<input v-model="editing.name" aria-label="课程名称" maxlength="120" required /></label><label class="study-field">课程备注<textarea v-model="editing.note" aria-label="课程备注" maxlength="1000" rows="2"></textarea></label><fieldset v-for="(meeting, index) in editing.meetings" :key="meeting.key" class="study-meeting-fields"><legend>安排 {{ index + 1 }}</legend><label class="study-field">地点<input v-model="meeting.location" :aria-label="`安排${index + 1}地点`" maxlength="240" /></label><div class="study-fields"><label class="study-field">星期<select v-model="meeting.day" :aria-label="`安排${index + 1}星期`"><option v-for="(day, dayIndex) in days" :key="day" :value="dayIndex + 1">星期{{ day }}</option></select></label><label class="study-field">开始节次<select v-model="meeting.startPeriod" :aria-label="`安排${index + 1}开始节次`"><option v-for="period in 13" :key="period" :value="period">第 {{ period }} 节</option></select></label><label class="study-field">结束节次<select v-model="meeting.endPeriod" :aria-label="`安排${index + 1}结束节次`"><option v-for="period in 13" :key="period" :value="period">第 {{ period }} 节</option></select></label></div><label class="study-field">教学周<input v-model="meeting.weeksText" :aria-label="`安排${index + 1}教学周`" placeholder="例如：1-8,10,12" maxlength="100" required /></label></fieldset><p v-if="!editing.meetings.length" class="study-muted">学校尚未提供可识别的具体安排，可修改课程名称和备注。</p><div class="study-modal-actions"><button type="button" class="study-text-button" :disabled="busy" @click="restoreCourse">恢复学校记录</button><button class="study-button study-button-primary" :disabled="busy">{{ busy ? '保存中…' : '保存课程修改' }}</button></div></form>
        <template v-else-if="selectedRoom"><p class="study-muted">金明校区 · {{ selectedRoom.building }} · {{ selectedRoom.floor }} 层<template v-if="selectedRoom.capacity"> · {{ selectedRoom.capacity }} 座</template></p><p v-if="dataset.demo" class="study-alert study-demo">示例数据，不代表实际空教室</p><p class="study-room-type">{{ selectedRoom.type || '教室' }}</p><button class="study-button study-button-small" :aria-pressed="favorite(selectedRoom.id)" :disabled="busy" @click="toggleFavorite(selectedRoom.id)">{{ favorite(selectedRoom.id) ? '★ 已收藏' : '☆ 收藏教室' }}</button><template v-if="selectedSchedule"><div class="study-availability" :class="{ occupied: selectedSchedule.occupied }"><b>{{ query.start }}—{{ query.end }} {{ selectedSchedule.occupied ? '有课程占用' : '课表无课' }}</b><span>{{ query.date }} · 第 {{ selectedSchedule.week }} 周</span></div><h3 class="study-schedule-title">这间教室的一天</h3><div class="study-timeline" role="img" :aria-label="`课程占用：${selectedSchedule.busy.map(item => core.clock(item.start) + '至' + core.clock(item.end)).join('；') || '无'}；完整无课区间：${selectedSchedule.free.map(item => core.clock(item.start) + '至' + core.clock(item.end)).join('；') || '无'}`"><span v-for="(interval, index) in selectedSchedule.busy" :key="index" class="study-busy-bar" :style="{ left: Math.max(0, (interval.start - 480) / 820 * 100) + '%', width: (Math.min(interval.end, 1300) - Math.max(interval.start, 480)) / 820 * 100 + '%' }"></span></div><div class="study-time-axis"><span>08:00</span><span>12:00</span><span>16:00</span><span>21:40</span></div><div class="study-intervals"><h4>完整无课区间</h4><p v-for="(interval, index) in selectedSchedule.free" :key="index">{{ core.clock(interval.start) }}—{{ core.clock(interval.end) }}<span>课表无课</span></p><p v-if="!selectedSchedule.free.length">当天没有可查询的无课区间。</p><h4>课程占用区间</h4><p v-for="(interval, index) in selectedSchedule.busy" :key="index" class="study-muted">{{ core.clock(interval.start) }}—{{ core.clock(interval.end) }}<span>课程占用</span></p><p v-if="!selectedSchedule.busy.length" class="study-muted">当天没有课程占用记录。</p></div></template><p v-else class="study-alert">请选择已导入学期内的日期和有效时段。</p><p class="study-muted study-caption">楼层按导入数据或教室编号推算，请到场核对。无课不等于现场空置；教室开放、临时活动、插座和实际空位请另行确认。</p></template>
      </section>
    </div>
    <AppDialog ref="dialog" />
  </div>
</template>
