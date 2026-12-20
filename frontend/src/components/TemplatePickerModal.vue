<script setup>
import { onMounted,ref } from 'vue'
import { api } from '../api'

const props=defineProps({draft:Object})
const emit=defineEmits(['close','apply'])
const panel=ref(null), custom=ref([]), form=ref(null), deleting=ref(null), busy=ref(false), error=ref('')
const builtIn=[
  ['课堂笔记','课程主题','主要概念','例题与笔记','课后任务'],
  ['康奈尔笔记','线索与问题','课堂记录','复习总结'],
  ['错题复盘','题目与我的解法','错因分析','正确思路','下次复习'],
  ['实验报告','实验目的','实验环境','步骤与结果','分析与结论'],
  ['周总结','本周完成','问题与复盘','下周计划'],
].map(([name,...sections]) => ({name,category:'内置',tags:[],content_md:'',
  content_html:sections.map(title => '<h2>'+title+'</h2><p><br></p>').join('')}))

async function run(work) {
  if(busy.value) return
  busy.value=true;error.value=''
  try { await work() }
  catch(e) { error.value=e.message }
  finally { busy.value=false }
}
function edit(item) { form.value={...item};deleting.value=null }
function create() {
  const {title,content_html,tags}=props.draft
  edit({name:title.slice(0,100),category:'',content_html,tags:[...tags]})
}
function save() {
  return run(async () => {
    const {id,name,category,content_html,tags}=form.value
    const body={name,category,content_html,tags}
    const saved=id ? await api.put('/api/templates/'+id,body) : await api.post('/api/templates',body)
    custom.value=id ? custom.value.map(item => item.id===id ? saved : item) : [saved,...custom.value]
    form.value=null
  })
}
function remove() {
  return run(async () => {
    await api.del('/api/templates/'+deleting.value.id)
    custom.value=custom.value.filter(row => row.id!==deleting.value.id)
    deleting.value=null
  })
}
onMounted(() => {panel.value.showModal();run(async () => {custom.value=await api.get('/api/templates')})})
</script>

<template>
  <dialog ref="panel" class="zh-dialog template-modal" aria-labelledby="note-templates-title" @close="emit('close')" @cancel.prevent="busy ? null : emit('close')">
    <div class="d-flex align-items-center justify-content-between flex-wrap gap-2 mb-2">
      <h2 id="note-templates-title" class="h5 mb-0">笔记模板</h2>
      <button type="button" class="btn btn-sm btn-outline-secondary" :disabled="busy" @click="emit('close')">关闭</button>
    </div>
    <p class="small text-muted">使用模板会创建一份新草稿。</p>
    <p v-if="error" class="alert alert-danger" role="alert">{{ error }}</p>
    <form v-if="form" class="zh-card p-3 mb-3" @submit.prevent="save">
      <h3 class="h6">{{ form.id ? '编辑模板' : '保存自定义模板' }}</h3>
      <label class="form-label">模板名称<input v-model="form.name" class="form-control" required maxlength="100"></label>
      <label class="form-label ms-sm-2">模板分类<input v-model="form.category" class="form-control" maxlength="50"></label>
      <div class="d-flex flex-wrap gap-2">
        <button class="btn btn-sm btn-primary" :disabled="busy">保存模板</button>
        <button type="button" class="btn btn-sm btn-outline-secondary" :disabled="busy" @click="form=null">取消编辑</button>
      </div>
    </form>
    <div v-if="deleting" class="alert alert-warning">
      <p class="text-break">确定删除「{{ deleting.name }}」？</p>
      <button type="button" class="btn btn-sm btn-danger me-2" :disabled="busy" @click="remove">确认删除模板</button>
      <button type="button" class="btn btn-sm btn-outline-secondary" :disabled="busy" @click="deleting=null">取消删除</button>
    </div>
    <h3 class="h6">内置模板</h3>
    <div class="d-flex gap-2 flex-wrap mb-3">
      <button v-for="item in builtIn" :key="item.name" type="button" class="btn btn-sm btn-outline-primary" :disabled="busy" @click="emit('apply',item)">{{ item.name }}</button>
    </div>
    <div class="d-flex align-items-center justify-content-between gap-2 flex-wrap mb-2">
      <h3 class="h6 mb-0">自定义模板</h3>
      <button v-if="draft" type="button" class="btn btn-sm btn-outline-primary" :disabled="busy" @click="create">将当前笔记存为模板</button>
    </div>
    <p v-if="busy" class="small text-muted" role="status">正在处理…</p>
    <p v-else-if="!custom.length" class="small text-muted">还没有自定义模板。</p>
    <ul v-else class="list-group">
      <li v-for="item in custom" :key="item.id" class="list-group-item d-flex flex-wrap align-items-center justify-content-between gap-2">
        <span class="text-break">{{ item.name }} <small v-if="item.category" class="text-muted">{{ item.category }}</small></span>
        <div class="d-flex gap-2">
          <button type="button" class="btn btn-sm btn-primary" :disabled="busy" :aria-label="'使用模板 '+item.name" @click="emit('apply',item)">使用</button>
          <button type="button" class="btn btn-sm btn-outline-secondary" :disabled="busy" :aria-label="'编辑模板 '+item.name" @click="edit(item)">编辑</button>
          <button type="button" class="btn btn-sm btn-outline-danger" :disabled="busy" :aria-label="'删除模板 '+item.name" @click="deleting=item;form=null">删除</button>
        </div>
      </li>
    </ul>
  </dialog>
</template>

<style scoped>
.template-modal { width:min(620px,calc(100% - 28px)); max-height:85dvh; overflow:auto; }
.template-modal::backdrop { background:#415e5570; backdrop-filter:blur(5px); }
</style>
