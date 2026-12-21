<script setup>
// 复习卡片按记忆曲线排期。
import {computed,nextTick,onBeforeUnmount,ref,watch} from 'vue'
import {useRoute} from 'vue-router'
import {api} from '../api'
import PageHeading from '../components/PageHeading.vue'
import {BACK_LIMIT,FRONT_LIMIT} from '../personal/flashcards'
import {rateFlashcard,ratings} from '../utils/flashcardSchedule'

const route=useRoute()
const rows=ref([]), clock=ref(new Date().toISOString()), revealed=ref(false)
const loading=ref(true), busy=ref(false), error=ref(''), loaded=ref(false)
const form=ref(null), question=ref(null), answer=ref(null), deleting=ref(null)
const noteFilter=computed(() => typeof route.query.note_id==='string' ? route.query.note_id : null)
const cardFilter=computed(() => typeof route.query.id==='string' ? route.query.id : null)
const serverDue=ref(new Set())
const isDue=card => serverDue.value.has(card.id) || card.due_at<=clock.value
const due=computed(() => rows.value.filter(isDue)
  .sort((a,b) => a.due_at.localeCompare(b.due_at) || a.id-b.id))
const current=computed(() => due.value[0])
const earliest=computed(() => rows.value.reduce((first,row) => row.due_at<first ? row.due_at : first,rows.value[0]?.due_at))
const formatDue=value => new Date(value).toLocaleString('zh-CN',{year:'numeric',month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit'})
const path='/api/flashcards'
const timer=setInterval(() => {clock.value=new Date().toISOString()},15000)
let sequence=0

async function load() {
  const version=++sequence
  loading.value=true;loaded.value=false;error.value=''
  form.value=null;deleting.value=null;revealed.value=false
  try {
    const params=new URLSearchParams()
    if(noteFilter.value!==null) params.set('note_id',noteFilter.value)
    const dueParams=new URLSearchParams(params)
    dueParams.set('due_only','1')
    const [result,eligible]=await Promise.all([api.get(path+'?'+params),api.get(path+'?'+dueParams)])
    if(version===sequence) {
      rows.value=cardFilter.value===null ? result : result.filter(card => String(card.id)===cardFilter.value)
      serverDue.value=new Set(eligible.map(card => card.id))
      loaded.value=true;clock.value=new Date().toISOString()
    }
  } catch(e) {
    if(version===sequence) error.value=e.message
  } finally {
    if(version===sequence) loading.value=false
  }
}
watch([noteFilter,cardFilter],load,{immediate:true})
watch(() => current.value?.id,() => {revealed.value=false})
onBeforeUnmount(() => {++sequence;clearInterval(timer)})

async function change(work) {
  if(busy.value || loading.value) return
  busy.value=true;error.value=''
  const version=sequence
  try {await work(version)}
  catch(e) {if(version===sequence) error.value=e.message}
  finally {busy.value=false}
}
function updateRow(saved) {
  if(saved.reps===0) serverDue.value.add(saved.id)
  else serverDue.value.delete(saved.id)
  rows.value=rows.value.some(row => row.id===saved.id)
    ? rows.value.map(row => row.id===saved.id ? saved : row)
    : [...rows.value,saved]
  clock.value=new Date().toISOString()
}
async function reveal() {
  revealed.value=true
  await nextTick()
  answer.value?.focus()
}
function rate(rating) {
  const card=current.value
  if(!card || !revealed.value) return
  return change(async version => {
    const review=rateFlashcard(card,rating,new Date(Math.max(Date.now(),Date.parse(card.due_at))))
    const saved=await api.post(path+'/'+card.id+'/review',review)
    if(version===sequence) {updateRow(saved);revealed.value=false}
  })
}
async function edit(card=null) {
  deleting.value=null
  form.value=card ? {id:card.id,front:card.front,back:card.back} : {id:null,front:'',back:''}
  await nextTick()
  question.value.focus()
}
function save() {
  return change(async version => {
    const {id,front,back}=form.value
    const body={front,back}
    if(id===null && noteFilter.value!==null) body.note_id=Number(noteFilter.value)
    const saved=id===null ? await api.post(path,body) : await api.put(path+'/'+id,body)
    if(version===sequence) {updateRow(saved);form.value=null}
  })
}
function remove() {
  return change(async version => {
    const id=deleting.value
    await api.del(path+'/'+id)
    if(version===sequence) {rows.value=rows.value.filter(row => row.id!==id);deleting.value=null}
  })
}
</script>

<template>
  <section class="zh-module p-4 flashcards-page">
    <PageHeading title="复习闪卡" icon="flashcards">
      <RouterLink v-if="noteFilter!==null || cardFilter!==null" :to="{name:'flashcards'}" class="btn btn-outline-secondary">全部闪卡</RouterLink>
    </PageHeading>
    <div v-if="error" class="alert alert-danger d-flex flex-wrap align-items-center gap-2" role="alert">
      <span>{{ error }}</span><button type="button" class="btn btn-sm btn-outline-secondary" :disabled="busy || loading" @click="load">刷新闪卡</button>
    </div>
    <p v-if="loading" class="text-muted" role="status">正在加载闪卡…</p>
    <template v-else-if="loaded">
      <section class="zh-card p-3 p-md-4 mb-3" aria-labelledby="due-heading">
        <h2 id="due-heading" class="h5" aria-live="polite">待复习 {{ due.length }} 张</h2>
        <template v-if="current">
          <p class="flashcard-copy fs-5 fw-semibold mt-3">{{ current.front }}</p>
          <button v-if="!revealed" type="button" class="btn btn-primary" @click="reveal">显示答案</button>
          <template v-else>
            <p ref="answer" tabindex="-1" class="flashcard-copy flashcard-back rounded p-3">{{ current.back }}</p>
            <div class="d-flex flex-wrap gap-2" aria-label="复习评分">
              <button v-for="[rating,label] in ratings" :key="rating" type="button" class="btn btn-outline-primary"
                :disabled="busy" @click="rate(rating)">{{ label }}</button>
            </div>
          </template>
        </template>
        <p v-else-if="rows.length" class="mb-0" role="status">当前待复习已清零。下次到期 {{ formatDue(earliest) }}</p>
        <p v-else class="text-muted mb-0">{{ cardFilter===null ? '还没有闪卡。可以在此添加，或从笔记生成。' : '这张闪卡已不存在。' }}</p>
      </section>
      <section class="zh-card p-3 p-md-4" aria-labelledby="card-list-heading">
        <div class="d-flex flex-wrap align-items-center justify-content-between gap-2">
          <h2 id="card-list-heading" class="h5 mb-0">{{ cardFilter!==null ? '所选闪卡' : noteFilter===null ? '全部闪卡' : '此笔记的闪卡' }}</h2>
          <button v-if="cardFilter===null" type="button" class="btn btn-sm btn-outline-primary" :disabled="busy" @click="edit()">新建闪卡</button>
        </div>
        <form v-if="form" class="my-3" @submit.prevent="save">
          <label class="form-label d-block">问题<textarea ref="question" v-model="form.front" class="form-control" rows="2" required :maxlength="FRONT_LIMIT" /></label>
          <label class="form-label d-block">答案<textarea v-model="form.back" class="form-control" rows="3" required :maxlength="BACK_LIMIT" /></label>
          <div class="d-flex flex-wrap gap-2">
            <button class="btn btn-primary" :disabled="busy">保存闪卡</button>
            <button type="button" class="btn btn-outline-secondary" :disabled="busy" @click="form=null">取消编辑</button>
          </div>
        </form>
        <ul v-if="rows.length" class="list-unstyled mb-0 mt-2">
          <li v-for="card in rows" :key="card.id" class="py-2 border-top">
            <div class="d-flex flex-wrap align-items-center justify-content-between gap-2">
              <div class="flashcard-copy">
                <strong>{{ card.front }}</strong>
                <div class="small text-muted">
                  {{ isDue(card) ? '待复习' : '到期 '+formatDue(card.due_at) }}
                  <template v-if="card.source_note">
                    · <span v-if="card.source_note.is_deleted">{{ card.source_note.title }}（来源笔记在回收站）</span>
                    <RouterLink v-else :to="{name:'notes',query:{id:card.source_note.id}}">{{ card.source_note.title }}</RouterLink>
                  </template>
                </div>
              </div>
              <div class="d-flex gap-2">
                <button type="button" class="btn btn-sm btn-outline-secondary" :disabled="busy" @click="edit(card)">编辑</button>
                <button type="button" class="btn btn-sm btn-outline-danger" :disabled="busy" @click="deleting=card.id;form=null">删除</button>
              </div>
            </div>
            <div v-if="deleting===card.id" class="mt-2 d-flex align-items-center flex-wrap gap-2">
              <span>删除这张闪卡？</span>
              <button type="button" class="btn btn-sm btn-danger" :disabled="busy" @click="remove">确认删除</button>
              <button type="button" class="btn btn-sm btn-outline-secondary" :disabled="busy" @click="deleting=null">取消删除</button>
            </div>
          </li>
        </ul>
      </section>
    </template>
  </section>
</template>

<style scoped>
.flashcard-copy { min-width:0; overflow-wrap:anywhere; white-space:pre-wrap; }
.flashcard-back { background:var(--zh-field); color:var(--zh-ink); }
</style>
