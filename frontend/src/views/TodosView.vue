<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { api } from '../api'
import { today } from '../utils/dates'
import AppDialog from '../components/AppDialog.vue'
import PageHeading from '../components/PageHeading.vue'
import { useUnsaved } from '../composables/useUnsaved'
import { useComposeCommand } from '../composables/useComposeCommand'

const route=useRoute(), dialog=ref(null), todos=ref([]), notes=ref([]), filter=ref(''), error=ref(''), busy=ref(false), editing=ref(null)
const refreshWarning=ref(''), quickTitle=ref(''), quickError=ref('')
const empty=() => ({title:'', due_date:null, note_id:null})
const form=ref(empty()), baseline=ref(JSON.stringify(empty()))
const showForm=ref(false)
const dirty=computed(() => JSON.stringify(form.value) !== baseline.value)
const quickDirty=computed(() => Boolean(quickTitle.value.trim()))
const clear=() => { editing.value=null; form.value=empty(); baseline.value=JSON.stringify(form.value);showForm.value=false }
function clearQuick() { quickTitle.value=''; quickError.value='' }
// The two editors are mutually exclusive. A route change must only save the active draft.
const check=useUnsaved(
  computed(() => showForm.value ? dirty.value : quickDirty.value),
  dialog,
  () => showForm.value ? save() : quickAdd(),
  () => { if (showForm.value) baseline.value=JSON.stringify(form.value); else clearQuick() },
)

const day=ref(today())
let dateTimer
const rows=computed(() => filter.value === '' ? todos.value : todos.value.filter(row => row.done === (filter.value === '1')))
const groups=computed(() => {
  const overdue=[], pending=[], done=[]
  for (const row of rows.value) {
    if (row.done) done.push(row)
    else if (row.due_date && row.due_date < day.value) overdue.push(row)
    else pending.push(row)
  }
  return { completed:done.length, visible:[
    {key:'overdue', label:'已逾期', items:overdue},
    {key:'pending', label:'待完成', items:pending},
    {key:'done', label:'已完成', items:done},
  ].filter(group => group.items.length) }
})
const completed=computed(() => groups.value.completed)

let loadId=0
async function load() {
  const id=++loadId
  const list=await api.get('/api/todos')
  if (id !== loadId) return
  todos.value=list
  day.value=today()
  const sources=await api.get('/api/notes')
  if (id !== loadId) return
  notes.value=sources
  refreshWarning.value=''
}
async function run(work) { error.value=''; try { return await work() } catch(e) { error.value=e.message; return null } }
async function refreshAfterSave() {
  try { await load() }
  catch(e) { refreshWarning.value='待办已保存，但列表未能刷新。'+e.message }
}
function onQuickEnter(event) {
  if (event.isComposing || event.keyCode === 229) return
  event.preventDefault()
  if (!event.repeat) quickAdd()
}
async function quickAdd() {
  if (busy.value || showForm.value || !quickDirty.value) return false
  busy.value=true
  error.value=''
  quickError.value=''
  try {
    await api.post('/api/todos', {title:quickTitle.value.trim()})
    clearQuick()
    if (filter.value === '1') filter.value=''
    await refreshAfterSave()
    return true
  } catch (e) {
    quickError.value=e.message
    return false
  } finally { busy.value=false }
}
async function edit(row) {
  if(busy.value || !(await check())) return
  editing.value=row.id; form.value={title:row.title, due_date:row.due_date, note_id:row.note_id}; baseline.value=JSON.stringify(form.value)
  showForm.value=true;await nextTick();document.querySelector('#todo-title')?.scrollIntoView({block:'nearest'})
}
async function startCreate(){if(!busy.value && await check()){clear();showForm.value=true;await nextTick();document.querySelector('#todo-title')?.focus()}}
async function save() {
  if(busy.value) return false
  if(!form.value.title.trim()) { error.value='标题不能为空'; return false }
  busy.value=true; refreshWarning.value=''
  const submitted=JSON.stringify(form.value), id=editing.value
  const data={...form.value, due_date:form.value.due_date || null}
  try {
    const saved=await run(() => id ? api.put(`/api/todos/${id}`, data) : api.post('/api/todos', data))
    if(!saved) return false
    if(JSON.stringify(form.value) === submitted) clear()
    else {editing.value=saved.id; baseline.value=submitted}
    if(!id && filter.value === '1') filter.value=''
    await refreshAfterSave()
    return !dirty.value
  } finally { busy.value=false }
}
async function cancel() { if(!busy.value && await check()) clear() }
async function toggle(row, input) {
  busy.value=true
  try {
    const saved=await run(() => api.put(`/api/todos/${row.id}`, {done:!row.done}))
    if (!saved) { input.checked=row.done; return }
    row.done=saved.done
    await refreshAfterSave()
  } finally { busy.value=false }
}
async function remove(row) {
  if(busy.value || !(await dialog.value.open({title:'删除待办', message:`删除「${row.title}」？`}))) return
  await run(async () => { await api.del(`/api/todos/${row.id}`); if(editing.value === row.id) clear(); await load() })
}
function openRequested(id) {
  return run(async () => {
    const row=rows.value.find(todo => todo.id===Number(id)) ?? await api.get('/api/todos/'+encodeURIComponent(id))
    if(route.name==='todos' && route.query.id===id) await edit(row)
  })
}
watch(() => route.query.id,id => {if(route.name==='todos' && id) openRequested(id)})
onMounted(() => {
  dateTimer=setInterval(() => { day.value=today() }, 60000)
  run(async () => {await load();if(route.query.id) await openRequested(route.query.id)})
})
onBeforeUnmount(() => clearInterval(dateTimer))
useComposeCommand('todos',startCreate)
</script>

<template>
  <div class="zh-module p-4 todos-page">
    <PageHeading title="待办" caption="随手记录，随时回到笔记。" icon="todo" tone="peach">
      <button class="btn btn-sm btn-outline-secondary" :disabled="busy" @click="startCreate">添加待办</button>
    </PageHeading>
    <div v-if="error" class="alert alert-danger" role="alert">{{ error }}</div>
    <div v-if="refreshWarning" class="alert alert-warning" role="status">
      {{ refreshWarning }}
      <button type="button" class="btn btn-sm btn-outline-secondary" :disabled="busy" @click="refreshAfterSave">重试加载</button>
    </div>
    <form v-if="showForm" class="zh-card p-3 mb-3 zh-create-panel" @submit.prevent="save">
      <h2 class="h6">{{ editing ? '编辑待办' : '新增待办' }}</h2>
      <div class="row g-2">
        <div class="col-md-5">
          <label class="form-label d-block" for="todo-title">待办内容</label>
          <input id="todo-title" v-model="form.title" class="form-control" placeholder="待办标题" aria-label="待办标题" maxlength="200" required />
        </div>
        <div class="col-md-3">
          <label class="form-label d-block" for="todo-date">截止日期（可选）</label>
          <input id="todo-date" v-model="form.due_date" class="form-control" type="date" aria-label="截止日期" />
        </div>
        <div class="col-md-4">
          <label class="form-label d-block" for="todo-note">关联笔记</label>
          <select id="todo-note" v-model="form.note_id" class="form-select" aria-label="关联笔记">
            <option :value="null">独立待办 / 解除关联</option>
            <option v-if="form.note_id && !notes.some(n => n.id === form.note_id)" :value="form.note_id">来源笔记在回收站（保留关联）</option>
            <option v-for="note in notes" :key="note.id" :value="note.id">{{ note.title }}</option>
          </select>
        </div>
      </div>
      <div class="d-flex gap-2 mt-3">
        <button class="btn btn-primary" :disabled="busy">{{ busy ? '保存中…' : editing ? '保存待办' : '新增待办' }}</button>
        <button type="button" class="btn btn-outline-secondary" @click="cancel">取消编辑</button>
      </div>
    </form>
    <div v-else class="todo-quick">
      <input v-model="quickTitle" type="text" class="form-control" maxlength="200" aria-label="快速添加待办"
        :aria-invalid="Boolean(quickError)" :aria-describedby="quickError ? 'todo-quick-error' : undefined"
        placeholder="记一条待办，回车创建" enterkeyhint="done" :readonly="busy"
        @input="quickError=''" @keydown.enter="onQuickEnter" />
      <button type="button" class="btn btn-primary" :disabled="busy" @click="quickAdd">快速添加</button>
      <p v-if="quickError" id="todo-quick-error" class="small text-danger mb-0" role="alert">{{ quickError }}</p>
    </div>

    <div class="zh-todo-filters">
      <select v-model="filter" class="form-select w-auto zh-todo-status" aria-label="完成状态筛选">
        <option value="">全部待办</option><option value="0">未完成</option><option value="1">已完成</option>
      </select>
      <span class="zh-todo-filter-note">当前已完成 {{ completed }}/{{ rows.length }} · {{ rows.length ? Math.round(completed / rows.length * 100) : 0 }}%</span>
    </div>
    <div class="zh-card todo-list">
      <p v-if="!rows.length && !refreshWarning && !error" class="text-muted text-center p-4 mb-0">{{ filter ? '当前筛选下没有待办。' : '还没有待办，试试在上方快速添加。' }}</p>
      <section v-for="group in groups.visible" :key="group.key" class="todo-group" :class="group.key" :aria-labelledby="'todo-'+group.key">
        <h2 :id="'todo-'+group.key">{{ group.label }} <span>({{ group.items.length }})</span></h2>
        <article v-for="row in group.items" :key="row.id" class="zh-list-row">
          <label class="todo-check">
            <input type="checkbox" class="form-check-input" :checked="row.done" :disabled="busy"
              :aria-label="'完成'+row.title" @change="toggle(row, $event.target)" />
          </label>
          <strong class="todo-title">{{ row.title }}</strong>
          <div class="zh-todo-actions">
            <button class="btn btn-sm btn-outline-secondary" :disabled="busy" @click="edit(row)">编辑</button>
            <button class="btn btn-sm btn-outline-danger" :disabled="busy" @click="remove(row)">删除</button>
          </div>
          <div class="todo-meta">
            <span class="todo-date">{{ row.due_date ? '截止 '+row.due_date : '无截止日期' }}</span>
            <template v-if="row.source_note">
              <span v-if="row.source_note.is_deleted">{{ row.source_note.title }}（来源笔记在回收站）</span>
              <RouterLink v-else :to="'/notes?id='+row.source_note.id">返回笔记：{{ row.source_note.title }}</RouterLink>
            </template>
          </div>
        </article>
      </section>
    </div>
    <AppDialog ref="dialog" />
  </div>
</template>

<style scoped>
html[data-theme=eye] .todos-page { --zh-danger:#884d40; }
.todo-quick { display:grid; grid-template-columns:minmax(0,1fr) auto; gap:8px; }
.todo-quick input { min-width:0; }
.todo-quick p { grid-column:1/-1; }
.zh-todo-filters { display:flex; align-items:center; justify-content:space-between; flex-wrap:wrap; gap:8px; margin:14px 0; }
.zh-todo-filter-note { color:var(--zh-ink-soft); font-size:13px; font-variant-numeric:tabular-nums; }
.todo-list { padding:0 clamp(12px,2vw,24px); }
.todo-group { padding:16px 0 6px; }
.todo-group + .todo-group { border-top:1px solid var(--zh-line); }
.todo-group h2 { width:fit-content; margin:0 0 4px; font-size:15px; font-weight:650; color:var(--zh-brand-dark); }
.todo-group h2 span { font-variant-numeric:tabular-nums; font-weight:500; }
.overdue h2 { color:var(--zh-danger); }
.zh-list-row { display:grid; grid-template-columns:36px minmax(0,1fr) auto; align-items:center; gap:4px 6px; padding:10px 0; }
.zh-list-row + .zh-list-row { border-top:1px solid var(--zh-line); }
.todo-check { display:grid; place-items:center; min-height:40px; grid-row:1/3; cursor:pointer; }
.todo-check input { width:20px; height:20px; margin:0; cursor:pointer; border-radius:7px; }
.todo-title { font-size:16px; font-weight:600; overflow-wrap:anywhere; }
.zh-todo-actions { grid-column:3; grid-row:1/3; }
.zh-todo-actions .btn { border:0; }
.todo-meta { grid-column:2; display:flex; align-items:center; gap:5px 8px; flex-wrap:wrap; font-size:12px; color:var(--zh-ink-soft); overflow-wrap:anywhere; }
.todo-date, .todo-meta a { padding:3px 9px; border-radius:12px; background:var(--zh-field); }
.todo-meta a { color:var(--zh-brand-dark); background:var(--zh-brand-light); text-decoration:none; }
.todo-meta a:hover { text-decoration:underline; }
.overdue .todo-date { color:var(--zh-danger); background:var(--zh-danger-soft); }
.done h2, .done .todo-title { color:var(--zh-ink-soft); }
.done .todo-title { text-decoration:line-through; font-weight:400; }
html[data-compact=true] .zh-list-row { padding-block:6px; }
@media (max-width:575px) {
  .todo-quick .btn { padding-inline:12px; font-size:14px; }
  .todo-group { padding:12px 0 5px; }
  .zh-list-row { grid-template-columns:30px minmax(0,1fr) auto; gap:2px 4px; padding:6px 0; }
  .todo-check, .zh-todo-actions { grid-row:1; }
  .todo-meta { grid-column:2/-1; }
}
</style>
