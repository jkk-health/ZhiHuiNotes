<script setup>
import {computed,nextTick,onBeforeUnmount,onMounted,ref,watch} from 'vue'
import {useRouter} from 'vue-router'
import {api} from '../api'
import {appearance,saveAppearance} from '../stores/appearance'

const router=useRouter(), panel=ref(null), input=ref(null), query=ref('')
const results=ref([]), active=ref(0), searching=ref(false), busy=ref(false), error=ref('')
const groups={notes:'笔记',todos:'待办',mindmaps:'思维导图',flashcards:'闪卡'}
const commands=[
  {title:'新建笔记',to:{name:'notes',query:{compose:'1'}}},
  {title:'新建待办',to:{name:'todos',query:{compose:'1'}}},
  {title:'新建记账',to:{name:'bills',query:{compose:'1'}}},
  {title:'去复习',to:{name:'flashcards'}},
  {title:'打开知识图谱',to:{name:'graph'}},
  {title:'打开概览',to:{name:'dashboard'}},
  ...[['light','浅色'],['dark','黑夜'],['eye','护眼'],['system','系统']].map(([theme,label]) =>
    ({title:'切换到'+label+'模式',theme})),
].map(option => ({...option,group:'命令',key:option.title}))
const options=computed(() => {
  const term=query.value.trim().toLowerCase()
  return [...commands.filter(option => option.title.toLowerCase().includes(term)),...results.value]
})
let pending, sequence=0

function resetSearch() {
  clearTimeout(pending);++sequence
  results.value=[];active.value=0;searching.value=false;error.value=''
}
async function open() {
  if(!panel.value.open) {
    query.value='';resetSearch();panel.value.showModal()
  }
  await nextTick()
  input.value.focus()
}
function close() {
  if(busy.value) return
  resetSearch()
  panel.value.close()
}
function handleKey(event) {
  if(event.isComposing) return
  if(event.key==='Escape') {
    event.preventDefault()
    close()
    return
  }
  if(event.target!==input.value) return
  if(event.key==='ArrowUp' || event.key==='ArrowDown') {
    event.preventDefault()
    move(event.key==='ArrowUp' ? -1 : 1)
  } else if(event.key==='Enter') {
    event.preventDefault()
    choose(options.value[active.value])
  }
}
defineExpose({open})

watch(query,value => {
  resetSearch()
  const term=value.trim()
  if(!term || !panel.value.open) return
  const version=sequence
  searching.value=true
  pending=setTimeout(async () => {
    try {
      const groupsFound=await api.get('/api/search?'+new URLSearchParams({q:term}))
      if(version!==sequence) return
      results.value=Object.entries(groups).flatMap(([name,group]) => groupsFound[name].map(row => ({
        title:row.title,group,key:name+row.id,to:{name,query:{id:row.id}},
      })))
    } catch(e) {
      if(version===sequence) error.value=e.message
    } finally {
      if(version===sequence) searching.value=false
    }
  },180)
})

async function choose(option) {
  if(!option || busy.value) return
  if(option.to) {
    close()
    await router.push(option.to)
    return
  }
  busy.value=true;error.value=''
  try {
    await saveAppearance({...appearance.value,theme:option.theme})
    busy.value=false;close()
  } catch(e) {error.value=e.message}
  finally {busy.value=false}
}
async function move(delta) {
  if(!options.value.length) return
  active.value=(active.value+delta+options.value.length)%options.value.length
  await nextTick()
  document.getElementById('palette-option-'+active.value)?.scrollIntoView({block:'nearest'})
}
function shortcut(event) {
  if(event.isComposing || !(event.ctrlKey || event.metaKey) || event.altKey || event.key.toLowerCase()!=='k') return
  if(!panel.value.open && document.querySelector('dialog[open], .zh-dialog-mask, .study-modal, [data-overlay-layer]')) return
  event.preventDefault()
  open()
}
onMounted(() => window.addEventListener('keydown',shortcut))
onBeforeUnmount(() => {clearTimeout(pending);++sequence;window.removeEventListener('keydown',shortcut)})
</script>

<template>
  <dialog ref="panel" class="zh-dialog command-palette" aria-labelledby="palette-title" @cancel.prevent="close" @keydown="handleKey">
    <div class="d-flex justify-content-between align-items-center gap-2 mb-3">
      <h2 id="palette-title" class="h5 mb-0">全局搜索</h2>
      <button type="button" class="btn btn-sm btn-outline-secondary" :disabled="busy" @click="close">关闭</button>
    </div>
    <input ref="input" v-model="query" type="search" class="form-control mb-2" role="combobox"
      aria-label="搜索工作台" aria-autocomplete="list" :aria-expanded="options.length>0" aria-controls="palette-options"
      :aria-activedescendant="options.length ? 'palette-option-'+active : undefined"
      placeholder="搜索笔记、待办、思维导图和闪卡" maxlength="120" autocomplete="off" :disabled="busy">
    <p v-if="error" class="alert alert-danger small mb-2" role="alert">{{ error }}</p>
    <p v-if="searching" class="small text-muted mb-2" role="status">正在搜索…</p>
    <p v-else-if="!error && !options.length" class="small text-muted mb-2" role="status">没有匹配项。</p>
    <ul id="palette-options" class="list-unstyled mb-0 palette-options" role="listbox" aria-label="命令和搜索结果">
      <li v-for="(option,index) in options" :id="'palette-option-'+index" :key="option.key" role="option"
        :aria-selected="index===active" class="palette-option" @click="choose(option)">
        <span>{{ option.title }}</span><small>{{ option.group }}</small>
      </li>
    </ul>
  </dialog>
</template>

<style scoped>
.command-palette { width:min(610px,calc(100% - 24px)); max-height:85dvh; overflow:auto; }
.command-palette::backdrop { background:#415e5570; backdrop-filter:blur(5px); }
.palette-options { max-height:48dvh; overflow:auto; }
.palette-option { display:flex; justify-content:space-between; gap:12px; align-items:center; padding:9px 11px; border-radius:8px; cursor:pointer; overflow-wrap:anywhere; }
.palette-option small { color:var(--zh-ink-soft); white-space:nowrap; }
.palette-option:hover,.palette-option[aria-selected=true] { background:var(--zh-action); color:var(--zh-action-ink); }
</style>
