<script setup>
import { computed,onMounted,ref } from 'vue'
import { api } from '../api'
import { content } from '../personal/content'

const props=defineProps({noteId:{type:Number,required:true},canRestore:Boolean,restore:{type:Function,required:true}})
const emit=defineEmits(['close'])
const panel=ref(null), revisions=ref([]), selected=ref(null), action=ref(''), error=ref(''), busy=ref(false)
const path=`/api/notes/${props.noteId}/revisions`
const preview=computed(() => selected.value
  ? content.normalize(selected.value.content_html || null,selected.value.content_md).content_html : '')

async function run(work) {
  if(busy.value) return
  busy.value=true;error.value=''
  try { await work() }
  catch(e) { error.value=e.message }
  finally { busy.value=false }
}
function load() { return run(async () => { revisions.value=await api.get(path) }) }
function open(row) {
  return run(async () => {selected.value=await api.get(path+'/'+row.id);action.value=''})
}
function confirmAction() {
  return run(async () => {
    if(action.value==='restore') {
      if(props.canRestore && await props.restore(selected.value.id)) emit('close')
      else error.value='恢复未完成，请检查笔记编辑区的提示。'
    } else {
      await api.del(path+'/'+selected.value.id)
      revisions.value=revisions.value.filter(row => row.id!==selected.value.id)
      selected.value=null;action.value=''
    }
  })
}
function formatted(date) { return new Date(date).toLocaleString('zh-CN',{hour12:false}) }
onMounted(() => {panel.value.showModal();load()})
</script>

<template>
  <dialog ref="panel" class="zh-dialog note-modal" aria-labelledby="note-history-title" @close="emit('close')" @cancel.prevent="busy ? null : emit('close')">
    <h2 id="note-history-title" class="h5">版本历史</h2>
    <p class="small text-muted">正文、标题或标签改变时，系统保留编辑前的版本。每篇最多 20 个版本，大图笔记最多 5 个，空间不足时优先清理最旧版本。</p>
    <p v-if="error" class="alert alert-danger" role="alert">{{ error }}</p>
    <p v-if="busy" class="small text-muted" role="status">正在处理…</p>
    <p v-if="!busy && !error && !revisions.length" class="text-muted">暂无历史版本。</p>
    <ul v-if="revisions.length" class="list-group mb-3">
      <li v-for="row in revisions" :key="row.id" class="list-group-item d-flex flex-wrap justify-content-between align-items-center gap-2">
        <span class="text-break">{{ row.title }} <small class="text-muted d-block">{{ formatted(row.created_at) }} · {{ row.char_count }} 字</small></span>
        <button type="button" class="btn btn-sm btn-outline-secondary" :disabled="busy" @click="open(row)">预览版本</button>
      </li>
    </ul>
    <section v-if="selected" class="zh-card p-3 mb-3">
      <h3 class="h6 text-break">{{ selected.title }}</h3>
      <p v-if="selected.tags.length" class="small text-muted">{{ selected.tags.join('、') }}</p>
      <div class="note-version-preview text-break" v-html="preview"></div>
    </section>
    <p v-if="selected && !canRestore" class="small text-muted">请先保存当前笔记，再恢复历史版本。</p>
    <p v-if="action==='restore'">恢复此版本前会保留当前已保存内容。</p>
    <p v-if="action==='delete'">删除这条历史后无法恢复。</p>
    <div class="d-flex justify-content-end flex-wrap gap-2">
      <button type="button" class="btn btn-outline-secondary" :disabled="busy" @click="emit('close')">关闭</button>
      <template v-if="selected && !action">
        <button type="button" class="btn btn-outline-danger" :disabled="busy" @click="action='delete'">删除版本</button>
        <button type="button" class="btn btn-primary" :disabled="busy || !canRestore" @click="action='restore'">恢复此版本</button>
      </template>
      <template v-if="action">
        <button type="button" class="btn btn-outline-secondary" :disabled="busy" @click="action=''">取消{{ action==='restore' ? '恢复' : '删除' }}</button>
        <button type="button" class="btn" :class="action==='restore' ? 'btn-primary' : 'btn-danger'" :disabled="busy || (action==='restore' && !canRestore)" @click="confirmAction">{{ action==='restore' ? '确认恢复' : '确认删除' }}</button>
      </template>
    </div>
  </dialog>
</template>

<style scoped>
.note-modal { width:min(640px,calc(100% - 28px)); max-height:85dvh; overflow:auto; }
.note-modal::backdrop { background:#415e5570; backdrop-filter:blur(5px); }
.note-version-preview :deep(img) { max-width:100%; height:auto; }
</style>
