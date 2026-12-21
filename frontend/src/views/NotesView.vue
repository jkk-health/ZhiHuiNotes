<script setup>
// 本页面负责笔记列表筛选、编辑保存和未保存改动保护。
import { computed, inject, nextTick, onMounted, onBeforeUnmount, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { marked } from 'marked'
import { api } from '../api'
import RichTextEditor from '../components/RichTextEditor.vue'
import MindmapEditor from '../components/MindmapEditor.vue'
import AppDialog from '../components/AppDialog.vue'
import AppIcon from '../components/AppIcon.vue'
import AppMark from '../components/AppMark.vue'
import NoteBacklinks from '../components/NoteBacklinks.vue'
import NoteFileActions from '../components/NoteFileActions.vue'
import NoteHistoryModal from '../components/NoteHistoryModal.vue'
import TemplatePickerModal from '../components/TemplatePickerModal.vue'
import FlashcardPreview from '../components/FlashcardPreview.vue'
import { useUnsaved } from '../composables/useUnsaved'
import { useComposeCommand } from '../composables/useComposeCommand'
import { isPersonal,isNative,nativeStore } from '../personal/platform'
import { readNoteFile } from '../utils/noteTransfer'

marked.setOptions({ gfm:true, breaks:true })
const route = useRoute(), router = useRouter(), dialog = ref(null)
const notes = ref([]), trashed = ref([]), notebooks = ref([]), tags = ref([])
const activeId = ref(null), blank = ref(true), mode = ref('normal')
const search = ref(''), appliedSearch = ref(''), notebookFilter = ref(-1), tagFilter = ref(typeof route.query.tag === 'string' ? route.query.tag : ''), managingTags = ref(false)
const managingNotes = ref(false), selectedNoteIds = ref(new Set())
const saving = ref(false), loading = ref(false), detailLoading = ref(false), error = ref(''), listError = ref(''), refreshWarning = ref('')
const editingTags = ref(false), tagInput = ref('')
const hasFilters = computed(() => Boolean(search.value || appliedSearch.value || notebookFilter.value >= 0 || tagFilter.value))
const todos = ref([]), maps = ref([]), todoTitle = ref(''), action = ref('')
const ai = ref(null), aiMap = ref(null), chosenTags = ref([])
const flashcardPreview=ref(null), flashcardSaved=ref(0)
const recoveredDraft=ref(false)
const linkRevision=ref(0), showHistory=ref(false), showTemplates=ref(false)
const noteFile=ref(null), fileBusy=ref(false)
const initialized=ref(false)
const openPalette=inject('openPalette')
const filters=ref(false), more=ref(false), assistant=ref(false), tab=ref('AI 助手')
const editor=ref(null), assistantButton=ref(null), moreButton=ref(null), filterButton=ref(null)
const narrow=matchMedia('(max-width: 991.98px)')
const mobile=ref(isPersonal && narrow.matches)
function resize() { mobile.value=isPersonal && narrow.matches }
const sheet=computed(() => mobile.value && assistant.value)
let restoreEditor=false
function toggleAssistant() {
  more.value=false; filters.value=false
  assistant.value=!assistant.value
  nextTick(() => {
    if(assistant.value) document.querySelector('.note-assistant [aria-selected=true]')?.focus({preventScroll:true})
    else if(restoreEditor) editor.value?.focus()
    else assistantButton.value?.focus({preventScroll:true})
  })
}
function rememberEditor() { restoreEditor=document.activeElement?.classList.contains('ql-editor') }
function switchTab(event) {
  if(!['ArrowLeft','ArrowRight'].includes(event.key)) return
  event.preventDefault()
  tab.value=tab.value==='关联' ? 'AI 助手' : '关联'
  nextTick(() => document.querySelector('.note-assistant [aria-selected=true]')?.focus())
}
function closeMore() { more.value=false; moreButton.value?.focus() }
function closeFilters() { filters.value=false; filterButton.value?.focus() }
function escape(event) {
  if(event.key!=='Escape' || event.isComposing || event.defaultPrevented ||
    event.target.closest?.('dialog,.zh-dialog-mask,.mind-editor-expanded') ||
    document.querySelector('dialog[open],.zh-dialog-mask,.mind-editor-expanded')) return
  if(more.value) closeMore()
  else if(assistant.value) toggleAssistant()
  else if(filters.value) closeFilters()
}
function resetPanels() {
  assistant.value=false; more.value=false; filters.value=false; tab.value='AI 助手'
  action.value='';flashcardPreview.value=null;flashcardSaved.value=0;restoreEditor=false
}
narrow.addEventListener('change',resize)
window.addEventListener('keydown',escape)
onBeforeUnmount(() => {
  narrow.removeEventListener('change',resize)
  window.removeEventListener('keydown',escape)
  ++detailSequence
})
let draftTimer, draftPersistenceReady=false
const emptyDraft = () => ({ title:'', content_html:'', content_md:'', notebook_id:null, tags:[] })
const draft = ref(emptyDraft()), baseline = ref('')
const snapshot = (d = draft.value) => JSON.stringify([d.title, d.content_html, d.notebook_id, d.tags])
const dirty = computed(() => !blank.value && mode.value === 'normal' && baseline.value !== snapshot())
const discard = () => { baseline.value = snapshot() }
const checkLeave = useUnsaved(dirty, dialog, save, discard)
const activeNote = computed(() => notes.value.find(n => n.id === activeId.value))
const selectableNotes = computed(() => mode.value === 'trash' ? trashed.value : notes.value)
const personalList = computed(() => isPersonal && blank.value && (mode.value === 'trash' || notes.value.length > 0 || hasFilters.value))
const showListError = computed(() => mode.value === 'trash' || (isPersonal && blank.value))
const selectedCount = computed(() => selectedNoteIds.value.size)
const allNotesSelected = computed(() => selectableNotes.value.length > 0 && selectableNotes.value.every(note => selectedNoteIds.value.has(note.id)))
let detailSequence = 0, listSequence = 0, refreshSequence = 0
const ask = (options) => dialog.value.open(options)
async function attempt(work, feedback = error) { feedback.value = ''; try { return await work() } catch(e) { feedback.value = e.message; return null } }
async function loadNotes() {
  const sequence = ++listSequence
  loading.value = true
  const params = new URLSearchParams()
  if(notebookFilter.value >= 0) params.set('notebook_id', notebookFilter.value)
  if(tagFilter.value) params.set('tag', tagFilter.value)
  const query = search.value.trim()
  if(query) params.set('q', query)
  params.set('include_preview','1')
  try {
    const rows = await api.get(`/api/notes?${params}`)
    if(sequence === listSequence) { notes.value = rows; appliedSearch.value = query }
  }
  finally { if(sequence === listSequence) loading.value = false }
}
async function clearFilters() {
  search.value = ''; notebookFilter.value = -1; tagFilter.value = ''
  if(route.query.tag) await router.replace({query:{...route.query,tag:undefined}})
  await searchNotes()
}
function searchNotes() { return attempt(loadNotes, listError) }
async function reload() {
  const [trashRows, nbRows, tagRows] = await Promise.all([api.get('/api/notes?trash=1'), api.get('/api/notebooks'), api.get('/api/tags'), loadNotes()])
  trashed.value = trashRows; notebooks.value = nbRows; tags.value = tagRows
  const visibleIds = new Set(selectableNotes.value.map(note => note.id))
  selectedNoteIds.value = new Set([...selectedNoteIds.value].filter(id => visibleIds.has(id)))
}
async function loadRelated() {
  const id = activeId.value, sequence = detailSequence
  if(!id) { todos.value=[]; maps.value=[]; return }
  const [todoRows, mapRows] = await Promise.all([api.get(`/api/todos?note_id=${id}`), api.get(`/api/mindmaps?note_id=${id}`)])
  if(id === activeId.value && sequence === detailSequence) { todos.value=todoRows; maps.value=mapRows }
}
async function select(id) {
  if(id === activeId.value || saving.value || !(await checkLeave())) return
  resetPanels()
  const sequence = ++detailSequence
  detailLoading.value = true
  await attempt(async () => {
    const note = await api.get(`/api/notes/${id}`)
    if(sequence !== detailSequence) return
    activeId.value=id; blank.value=false; mode.value='normal'; refreshWarning.value=''
    draft.value={ title:note.title, content_html:note.content_html || marked.parse(note.content_md || ''), content_md:note.content_md, notebook_id:note.notebook_id, tags:note.tags }
    baseline.value=snapshot(); ai.value=null; aiMap.value=null; todos.value=[]; maps.value=[]
    try { await loadRelated() }
    catch(e) { if(sequence === detailSequence) error.value='关联内容暂时无法加载：'+e.message }
  })
  if(sequence === detailSequence) detailLoading.value=false
}
async function startNew() {
  if(saving.value || !(await checkLeave())) return
  managingNotes.value=false; selectedNoteIds.value=new Set()
  resetPanels()
  ++detailSequence; detailLoading.value=false; mode.value='normal'; blank.value=false; activeId.value=null; refreshWarning.value=''
  draft.value={...emptyDraft(), notebook_id:notebookFilter.value > 0 ? notebookFilter.value : null, tags:tagFilter.value ? [tagFilter.value] : []}
  baseline.value=snapshot(); ai.value=null; aiMap.value=null; todos.value=[]; maps.value=[]
  return true
}
async function applyTemplate(template) {
  showTemplates.value=false
  if(await startNew()) Object.assign(draft.value,{title:template.name,content_html:template.content_html,content_md:template.content_md,tags:[...template.tags]})
}
async function importNote(event) {
  const input=event.target, file=input.files[0]
  input.value=''
  if(!file || fileBusy.value) return
  fileBusy.value=true
  try {
    const imported=await readNoteFile(file)
    if(await startNew()) Object.assign(draft.value,imported)
  } catch(e) { (showListError.value ? listError : error).value=e.message }
  finally { fileBusy.value=false }
}
async function switchMode() {
  if(saving.value || !(await checkLeave())) return
  resetPanels()
  ++detailSequence; detailLoading.value=false; mode.value=mode.value === 'trash' ? 'normal' : 'trash'
  blank.value=true; activeId.value=null; draft.value=emptyDraft(); baseline.value=snapshot(); ai.value=null; aiMap.value=null; selectedNoteIds.value=new Set(); managingNotes.value=false
  await attempt(reload, listError)
}
async function backToList() {
  if(saving.value || !(await checkLeave())) return
  resetPanels()
  ++detailSequence; detailLoading.value=false; refreshWarning.value=''
  blank.value=true;activeId.value=null;draft.value=emptyDraft();baseline.value=snapshot();ai.value=null;aiMap.value=null
  await router.replace('/notes')
}
async function save() {
  if(saving.value || detailLoading.value) return false
  if(!draft.value.title.trim()) { error.value='标题不能为空'; return false }
  saving.value=true; refreshWarning.value=''
  const submitted=JSON.parse(JSON.stringify(draft.value)), submittedSnapshot=snapshot(submitted)
  try {
    const saved=await attempt(() => activeId.value ? api.put(`/api/notes/${activeId.value}`, submitted) : api.post('/api/notes', submitted))
    if(!saved) return false
    activeId.value=saved.id
    linkRevision.value++
    if(snapshot() === submittedSnapshot) {
      draft.value={title:saved.title, content_html:saved.content_html, content_md:saved.content_md, notebook_id:saved.notebook_id, tags:saved.tags}
      baseline.value=snapshot()
    } else baseline.value=submittedSnapshot
    await refreshAfterSave()
    if(!dirty.value && isPersonal) recoveredDraft.value=false
    return !dirty.value
  } finally { saving.value=false }
}
async function restoreRevision(revisionId) {
  if(!activeId.value || dirty.value || saving.value || detailLoading.value) return false
  saving.value=true;refreshWarning.value=''
  try {
    const note=await attempt(() => api.post(`/api/notes/${activeId.value}/revisions/${revisionId}/restore`,{}))
    if(!note) return false
    draft.value={title:note.title,content_html:note.content_html || marked.parse(note.content_md),content_md:note.content_md,
      notebook_id:note.notebook_id,tags:note.tags}
    editingTags.value=false;recoveredDraft.value=false;baseline.value=snapshot();linkRevision.value++
    await refreshAfterSave()
    return true
  } finally { saving.value=false }
}
async function refreshAfterSave() {
  const id = activeId.value, detail = detailSequence, refresh = ++refreshSequence
  const listRefresh = reload(), listRequest = listSequence
  const [list, related] = await Promise.allSettled([listRefresh, loadRelated()])
  if(list.status === 'fulfilled' && listRequest === listSequence) listError.value=''
  if(id !== activeId.value || detail !== detailSequence || refresh !== refreshSequence) return
  refreshWarning.value = list.status === 'rejected' || related.status === 'rejected'
    ? '笔记已保存，但列表或关联内容未能刷新。' : ''
}
async function ensureSaved() { return activeId.value && !dirty.value ? !detailLoading.value : save() }
async function remove() {
  more.value=false
  if(saving.value || !(await checkLeave()) || !(await ask({title:'移入回收站', message:'关联待办和导图会保留。确定移入回收站？'}))) return
  await attempt(async () => { await api.del(`/api/notes/${activeId.value}`); resetPanels(); ++detailSequence; activeId.value=null; blank.value=true; draft.value=emptyDraft(); await reload(); if(notes.value[0]) await select(notes.value[0].id) })
}
async function restore(note) { await attempt(async () => { await api.post(`/api/notes/${note.id}/restore`, {}); await reload() }, listError) }
async function pin(note, fromList = false) { await attempt(async () => { await api.put(`/api/notes/${note.id}`, {is_top:!note.is_top}); await reload() }, fromList ? listError : error) }
function toggleManageNotes() {
  managingNotes.value = !managingNotes.value
  if (!managingNotes.value) selectedNoteIds.value = new Set()
}
function toggleNoteSelection(id) {
  const next = new Set(selectedNoteIds.value)
  next.has(id) ? next.delete(id) : next.add(id)
  selectedNoteIds.value = next
}
function toggleAllNotes() {
  selectedNoteIds.value = allNotesSelected.value ? new Set() : new Set(selectableNotes.value.map(note => note.id))
}
function clearNoteSelection() { selectedNoteIds.value = new Set() }
async function runBulkAction() {
  const ids = [...selectedNoteIds.value]
  if (!ids.length || saving.value) return
  const restoring = mode.value === 'trash'
  const title = restoring ? '批量恢复笔记' : '批量移入回收站'
  const verb = restoring ? '恢复' : '移入回收站'
  if (!(await ask({title, message:`确定将选中的 ${ids.length} 篇笔记${verb}？`}))) return
  await attempt(async () => {
    const completed = [], failed = []
    for (let offset = 0; offset < ids.length; offset += 5) {
      const batch = ids.slice(offset, offset + 5)
      const results = await Promise.allSettled(batch.map(id => restoring
        ? api.post(`/api/notes/${id}/restore`, {})
        : api.del(`/api/notes/${id}`)))
      results.forEach((result, index) => (result.status === 'fulfilled' ? completed : failed).push(batch[index]))
    }
    if (!restoring && activeId.value && completed.includes(activeId.value)) {
      resetPanels(); ++detailSequence; activeId.value=null; blank.value=true; draft.value=emptyDraft(); baseline.value=snapshot()
    }
    selectedNoteIds.value = new Set(failed)
    managingNotes.value = failed.length > 0
    await reload()
    if (failed.length) listError.value = `${completed.length} 篇已${verb}，${failed.length} 篇处理失败，失败项仍保持选中。`
  }, listError)
}
async function editNotebook(kind) {
  const nb=notebooks.value.find(n => n.id === notebookFilter.value)
  if(kind === 'delete') {
    if(!(await ask({title:'删除笔记本', message:'笔记会归入未分组，不会丢失。'}))) return
    await attempt(async () => { await api.del(`/api/notebooks/${nb.id}`); if(draft.value.notebook_id === nb.id) draft.value.notebook_id=null; notebookFilter.value=-1; await reload() }, listError)
  } else {
    const name=await ask({type:'prompt', title:kind === 'new' ? '新建笔记本' : '重命名笔记本', label:'笔记本名称', value:nb?.name || ''})
    if(!name?.trim()) return
    await attempt(async () => { if(kind === 'new') await api.post('/api/notebooks', {name:name.trim()}); else await api.put(`/api/notebooks/${nb.id}`, {name:name.trim()}); await reload() }, listError)
  }
}
async function manageTag(tag, removeTag=false) {
  const value=await ask(removeTag ? {title:'删除标签', message:`删除「${tag.name}」？笔记会保留。`} : {type:'prompt', title:'重命名标签', value:tag.name})
  if(!value) return
  await attempt(async () => {
    if(removeTag) { await api.del(`/api/tags/${tag.id}`); draft.value.tags=draft.value.tags.filter(t => t !== tag.name); if(tagFilter.value === tag.name) tagFilter.value='' }
    else { if(!value.trim()) return; await api.put(`/api/tags/${tag.id}`, {name:value.trim()}); draft.value.tags=draft.value.tags.map(t => t === tag.name ? value.trim() : t); if(tagFilter.value === tag.name) tagFilter.value=value.trim() }
    await reload()
  }, listError)
}
async function filterTag(name) {
  tagFilter.value=tagFilter.value === name ? '' : name
  if(route.query.tag && route.query.tag!==tagFilter.value) await router.replace({query:{...route.query,tag:undefined}})
  await searchNotes()
}
function beginTagEdit(event) {
  tagInput.value=event.target.value
  editingTags.value=true
}
function setTags(event) {
  tagInput.value=event.target.value
  if(event.isComposing) return
  draft.value.tags=[...new Set(event.target.value.split(/[,，]/).map(s => s.trim()).filter(Boolean))] }
async function addTodo() {
  if(!todoTitle.value.trim() || !(await ensureSaved())) return
  await attempt(async () => { await api.post('/api/todos', {title:todoTitle.value, note_id:activeId.value}); todoTitle.value=''; await loadRelated() })
}
async function runAi(kind) {
  if(action.value || saving.value || detailLoading.value) return
  const sequence=detailSequence
  if(!(await ensureSaved()) || sequence!==detailSequence) return
  const id=activeId.value
  const current=() => id===activeId.value && sequence===detailSequence
  action.value=kind; error.value=''
  if(kind==='flashcards') flashcardSaved.value=0
  if(kind==='summary' || kind==='tags') ai.value=null
  try {
    const result=kind==='map' ? await api.post(`/api/notes/${id}/to-mindmap`,{})
      : await api.post(`/api/ai/${kind}`,{note_id:id})
    if(!current()) return
    if(kind==='map') await router.push(`/mindmaps?id=${result.id}`)
    else if(kind==='mindmap') { aiMap.value=result; more.value=false; tab.value='AI 助手'; assistant.value=true }
    else if(kind==='flashcards') flashcardPreview.value={noteId:id,result}
    else {
      ai.value=result
      if(kind==='tags') chosenTags.value=result.tags
    }
  } catch(e) {
    if(current()) error.value=e.message
  } finally { if(current()) action.value='' }
}
async function adoptAiMap() {
  if(!aiMap.value?.map_json || !activeId.value || saving.value) return
  if(!(await ask({title:'保存 AI 思维导图',message:'将当前 AI 导图保存为一张可继续编辑的新导图？'}))) return
  const id=activeId.value, sequence=detailSequence
  action.value='mindmap-save'
  try {
    const map=await api.post('/api/mindmaps',{title:(draft.value.title || 'AI 思维导图').trim(),note_id:activeId.value,map_json:aiMap.value.map_json})
    if(sequence!==detailSequence || id!==activeId.value) return
    aiMap.value=null
    await loadRelated()
    if(sequence===detailSequence && id===activeId.value) await router.push(`/mindmaps?id=${map.id}`)
  } catch(e) {
    if(sequence===detailSequence && id===activeId.value) error.value=e.message
  } finally { if(sequence===detailSequence) action.value='' }
}
function savedFlashcards(count) {
  flashcardPreview.value=null;flashcardSaved.value=count
}
async function adoptTags() {
  if(!(await ensureSaved())) return
  const id=activeId.value, sequence=detailSequence
  await attempt(async () => {
    const latest=await api.get(`/api/notes/${id}`)
    if(id!==activeId.value || sequence!==detailSequence) return
    draft.value.tags=[...new Set([...latest.tags, ...chosenTags.value])]
    if(await save()) ai.value=null
  })
}
async function copySummary() {
  try { if(isNative) await nativeStore.copyText({text:ai.value.summary});else await navigator.clipboard.writeText(ai.value.summary); await ask({type:'alert', title:'已复制', message:'摘要已复制。'}) }
  catch { await ask({type:'alert', title:'摘要', message:ai.value.summary}) }
}
watch(() => route.query.id, id => { if(id) select(Number(id)) })
watch([blank,activeId,mode],async () => {
  if(isPersonal) {await nextTick();requestAnimationFrame(() => window.scrollTo(0,0))}
})
async function persistDraft() {
  if(!isPersonal || !draftPersistenceReady) return
  try {
    if(dirty.value) await api.put('/api/personal/draft',{note_id:activeId.value,draft:JSON.parse(JSON.stringify(draft.value))})
    else await api.del('/api/personal/draft')
  } catch(e) {error.value='草稿保存失败：'+e.message}
}
watch([draft,dirty,activeId],() => {
  if(!isPersonal || !draftPersistenceReady) return
  clearTimeout(draftTimer);draftTimer=setTimeout(persistDraft,400)
},{deep:true})
onMounted(() => attempt(async () => {
  if(await attempt(reload, listError) === null) return
  if(!isPersonal) {
    if(route.query.id) await select(Number(route.query.id))
    else if(route.query.compose!=='1' && notes.value[0]) await select(notes.value[0].id)
  }
  if(isPersonal) {
    const pending=await api.get('/api/personal/draft')
    if(pending) {
      if(pending.note_id && notes.value.some(n => n.id===pending.note_id)) await select(pending.note_id)
      else {activeId.value=null;blank.value=false;draft.value=emptyDraft();baseline.value=snapshot()}
      draft.value=pending.draft;blank.value=false;recoveredDraft.value=true
    }
    draftPersistenceReady=true;window.addEventListener('zh-app-background',persistDraft)
    window.addEventListener('zh-notes-back',backToList)
    if(route.query.id && Number(route.query.id)!==activeId.value) await select(Number(route.query.id))
  }
}).finally(() => {initialized.value=true}))
useComposeCommand('notes',startNew,() => initialized.value)
onBeforeUnmount(() => {clearTimeout(draftTimer);window.removeEventListener('zh-app-background',persistDraft);window.removeEventListener('zh-notes-back',backToList);persistDraft()})
</script>

<template>
  <div class="zh-panes h-100" :class="{'personal-note-editing':isPersonal && !blank && mode==='normal','personal-note-list':personalList}" :data-personal-editor="isPersonal && !blank && mode==='normal'">
    <section class="zh-pane-list">
      <div class="list-top"><strong>{{ mode === 'trash' ? '回收站' : '我的笔记' }}</strong><div class="d-flex gap-1 flex-wrap justify-content-end"><button class="btn btn-sm" :class="managingNotes ? 'btn-primary' : 'btn-outline-secondary'" @click="toggleManageNotes">{{ managingNotes ? '完成管理' : '管理' }}</button><button class="btn btn-sm btn-outline-secondary" @click="switchMode">{{ mode === 'trash' ? '返回笔记' : `回收站 ${trashed.length}` }}</button><button v-if="mode !== 'trash'" class="btn btn-sm btn-primary" @click="startNew">＋ 笔记</button></div></div>
      <div v-if="mode !== 'trash'" class="list-controls">
        <form class="input-group input-group-sm" @submit.prevent="searchNotes"><input v-model="search" class="form-control" placeholder="搜索标题 / 正文" aria-label="搜索笔记" /><button class="btn btn-outline-secondary">搜索</button>
          <button ref="filterButton" type="button" class="btn btn-outline-secondary" aria-label="筛选与更多" :aria-expanded="filters" @click="filters=!filters">{{ filters ? '收起' : '筛选' }} ⋯</button>
        </form>
        <button v-if="hasFilters" type="button" class="zh-chip zh-chip-btn" @click="clearFilters">清除筛选</button>
        <div v-if="filters" class="note-filters" :data-overlay-layer="mobile ? 'menu' : undefined" @zh-close-layer="closeFilters">
          <select v-model.number="notebookFilter" class="form-select form-select-sm" aria-label="筛选笔记本" @change="searchNotes"><option :value="-1">全部笔记本</option><option :value="0">未分组</option><option v-for="nb in notebooks" :key="nb.id" :value="nb.id">{{ nb.name }}（{{ nb.note_count }}）</option></select>
        <div class="d-flex gap-1 mt-2"><button class="btn btn-sm btn-outline-secondary" @click="editNotebook('new')">新建笔记本</button><template v-if="notebookFilter > 0"><button class="btn btn-sm btn-outline-secondary" @click="editNotebook('rename')">重命名</button><button class="btn btn-sm btn-outline-danger" @click="editNotebook('delete')">删除</button></template></div>
        <div class="d-flex flex-wrap gap-1 mt-2">
          <span v-for="tag in tags" :key="tag.id" class="d-inline-flex align-items-center gap-1">
            <button type="button" class="zh-chip zh-chip-btn" :class="{active:tagFilter === tag.name}" :aria-pressed="managingTags ? undefined : tagFilter === tag.name" :aria-label="managingTags ? `重命名标签${tag.name}` : undefined" @click="managingTags ? manageTag(tag) : filterTag(tag.name)">{{ tag.name }}</button>
            <button v-if="managingTags" type="button" class="zh-tag-del" :aria-label="`删除标签${tag.name}`" @click="manageTag(tag, true)">×</button>
          </span>
          <button v-if="tags.length" class="zh-chip zh-chip-btn" @click="managingTags=!managingTags">{{ managingTags ? '完成管理' : '管理标签' }}</button>
        </div>
        <div class="d-flex flex-wrap gap-1 mt-2">
          <button type="button" class="btn btn-sm btn-outline-secondary" :disabled="fileBusy" @click="noteFile.click()">导入笔记</button>
          <button v-if="blank" type="button" class="btn btn-sm btn-outline-secondary" @click="showTemplates=true">笔记模板</button>
          <RouterLink to="/graph" class="btn btn-sm btn-outline-secondary">知识图谱</RouterLink>
        </div>
        </div>
      </div>
      <div v-if="managingNotes" class="zh-note-bulk-toolbar d-flex align-items-center gap-2 flex-wrap px-3 py-2 border-bottom" aria-label="批量笔记操作">
        <button class="btn btn-sm btn-outline-secondary" :disabled="!selectableNotes.length" @click="toggleAllNotes">{{ allNotesSelected ? '取消全选' : '全选' }}</button>
        <span class="small text-muted">已选 {{ selectedCount }} 篇</span>
        <button class="btn btn-sm btn-outline-secondary ms-auto" :disabled="!selectedCount" @click="clearNoteSelection">清空选择</button>
        <button class="btn btn-sm" :class="mode === 'trash' ? 'btn-outline-primary' : 'btn-outline-danger'" :disabled="!selectedCount" @click="runBulkAction">{{ mode === 'trash' ? '批量恢复' : '批量移入回收站' }}</button>
      </div>
      <div v-if="listError || (showListError && error)" class="alert alert-danger mx-3 mt-2 mb-0" role="alert">{{ listError || error }}</div>
      <div class="zh-pane-list-body">
        <template v-if="mode === 'trash'"><article v-for="note in trashed" :key="note.id" class="zh-note-item d-flex justify-content-between align-items-center gap-2" :class="{selected: selectedNoteIds.has(note.id)}" @click="managingNotes ? toggleNoteSelection(note.id) : null"><div class="d-flex align-items-center gap-2 min-w-0"><label v-if="managingNotes" class="zh-note-check" @click.stop><input class="form-check-input mt-0" type="checkbox" :checked="selectedNoteIds.has(note.id)" :aria-label="`选择${note.title}`" @change="toggleNoteSelection(note.id)" /></label><span class="text-truncate">{{ note.title }}</span></div><button v-if="!managingNotes" class="btn btn-sm btn-outline-primary" @click.stop="restore(note)">恢复</button></article><p v-if="!trashed.length" class="text-muted text-center p-3">回收站是空的</p></template>
        <template v-else><article v-for="note in notes" :key="note.id" class="zh-note-item note-row" :class="{active:activeId === note.id,selected: selectedNoteIds.has(note.id)}" @click="managingNotes ? toggleNoteSelection(note.id) : select(note.id)"><div class="d-flex justify-content-between gap-2 align-items-center"><div class="d-flex align-items-center gap-2 min-w-0"><label v-if="managingNotes" class="zh-note-check" @click.stop><input class="form-check-input mt-0" type="checkbox" :checked="selectedNoteIds.has(note.id)" :aria-label="`选择${note.title}`" @change="toggleNoteSelection(note.id)" /></label><button v-if="!managingNotes" type="button" class="zh-note-open text-truncate" :aria-current="activeId === note.id ? 'true' : undefined" @click.stop="select(note.id)">{{ note.title }}</button><strong v-else class="text-truncate">{{ note.title }}</strong></div><button v-if="!managingNotes" class="btn btn-sm zh-pin" :class="{'is-pinned':note.is_top}" :aria-pressed="note.is_top" :aria-label="note.is_top ? '取消置顶' : '置顶'" @click.stop="pin(note, true)"><AppIcon name="pin" /></button></div><p v-if="note.preview" class="note-preview">{{ note.preview }}</p><div class="meta"><span>{{ note.updated_at?.slice(0,10) }}</span><span v-for="tag in note.tags.slice(0,2)" :key="tag" class="zh-chip">{{ tag }}</span></div></article><p v-if="!loading && !notes.length" class="text-muted text-center p-3">没有符合条件的笔记</p></template>
      </div>
    </section>
    <div class="note-workspace" :class="{'has-map':aiMap && assistant && tab==='AI 助手'}">
    <section class="zh-pane-editor" :inert="sheet" @click="more && !$event.target.closest('.write-bar') && (more=false)">
      <header v-if="!blank && mode==='normal'" class="write-bar">
        <button v-if="isPersonal" class="note-icon" aria-label="返回笔记列表" @click="backToList"><AppIcon class="back-icon" name="chevronRight" /></button>
        <small role="status">{{ saving ? '正在保存' : dirty ? '有未保存的修改' : activeId ? '内容已保存' : '新笔记尚未创建' }}</small>
        <button v-if="mobile" class="note-icon" aria-label="全局搜索" @click="closeMore();openPalette()"><AppIcon name="search" /></button>
        <button ref="assistantButton" class="note-icon" aria-label="笔记助手" :aria-expanded="assistant" title="AI 助手与关联"
          @pointerdown="rememberEditor" @click="toggleAssistant"><AppIcon name="assistant" /><span v-if="!mobile">笔记助手</span></button>
        <button ref="moreButton" class="note-icon" aria-label="更多操作" title="版本、模板与导出" :aria-expanded="more" @click="more=!more;assistant=false"><AppIcon name="more" /></button>
        <button class="btn btn-sm btn-primary" :disabled="saving || detailLoading" @click="save">{{ saving ? '保存中…' : activeId ? '保存' : '创建' }}</button>
        <div v-if="activeId && !mobile" class="desktop-actions">
          <button v-if="activeNote" class="btn btn-sm btn-outline-secondary" @click="pin(activeNote)">{{ activeNote.is_top ? '取消置顶' : '置顶' }}</button>
          <button class="btn btn-sm btn-outline-danger" @click="remove">移入回收站</button>
        </div>
        <div v-if="more" class="write-more" data-overlay-layer="menu" @zh-close-layer="closeMore">
        <div v-if="activeId && mobile" class="mobile-actions">
          <button v-if="activeNote" class="btn btn-sm btn-outline-secondary" @click="pin(activeNote)">{{ activeNote.is_top ? '取消置顶' : '置顶' }}</button>
          <button class="btn btn-sm btn-outline-danger" @click="remove">移入回收站</button>
        </div>
          <NoteFileActions :key="activeId ?? 'new'" :draft="draft" />
          <button type="button" class="btn btn-sm btn-outline-secondary" @click="closeMore();showTemplates=true">笔记模板</button>
          <button v-if="activeId" type="button" class="btn btn-sm btn-outline-secondary" :disabled="detailLoading || saving" @click="closeMore();showHistory=true">版本历史</button>
        </div>
      </header>
      <div v-if="recoveredDraft" class="alert alert-info small">已恢复上次未保存的草稿。保存笔记后可继续整理。</div>
      <div v-if="error && !showListError && !assistant" class="alert alert-danger" role="alert">{{ error }}</div>
      <div v-if="refreshWarning && !blank && mode === 'normal'" class="alert alert-warning d-flex flex-wrap align-items-center gap-2" role="status"><span>{{ refreshWarning }}</span><button type="button" class="btn btn-sm btn-outline-secondary" @click="refreshAfterSave">重试刷新</button></div>
      <p v-if="detailLoading" class="text-muted">正在打开笔记…</p>
      <div v-if="mode === 'trash'" class="zh-card p-5 text-center text-muted">恢复笔记后可继续编辑；关联待办和导图始终保留。</div>
      <div v-else-if="blank" class="zh-card p-5 text-center zh-notes-empty"><AppMark /><h2>留住每个小灵感</h2><p class="text-muted">这里是你的笔记编辑区</p><div class="d-flex justify-content-center flex-wrap gap-2"><button class="btn btn-primary" @click="startNew">写第一篇笔记</button><RouterLink to="/dashboard" class="btn btn-outline-secondary">查看概览</RouterLink></div></div>
      <template v-else>
        <div class="write-paper" :class="{'pe-none opacity-75':detailLoading}">
          <input v-model="draft.title" class="form-control form-control-lg border-0 px-0 fw-bold mb-2" placeholder="无标题" aria-label="笔记标题" maxlength="200" />
          <div class="write-meta"><div class="min-w-0"><select v-model="draft.notebook_id" class="form-select form-select-sm" aria-label="笔记所属笔记本"><option :value="null">未分组</option><option v-for="nb in notebooks" :key="nb.id" :value="nb.id">{{ nb.name }}</option></select></div><div class="min-w-0"><input :value="editingTags ? tagInput : draft.tags.join(', ')" class="form-control form-control-sm" placeholder="标签（逗号分隔）" aria-label="笔记标签" @focus="beginTagEdit" @input="setTags" @compositionend="setTags" @blur="editingTags=false" /></div></div>
          <RichTextEditor ref="editor" :key="activeId ?? 'new'" v-model="draft.content_html" @text-change="draft.content_md=$event" @alert="message => ask({type:'alert', title:'提示', message})" />
        </div>
      </template>
    </section>
    <div v-if="sheet" class="sheet-shade" @click="toggleAssistant"></div>
    <aside v-if="assistant" class="note-assistant" :role="sheet ? 'dialog' : 'complementary'" aria-label="笔记助手"
      :aria-modal="sheet || undefined" :data-overlay-layer="sheet ? 'sheet' : 'drawer'" @zh-close-layer="toggleAssistant">
      <div class="assistant-head">
        <div role="tablist" aria-label="辅助功能" @keydown="switchTab">
          <button v-for="name in ['AI 助手','关联']" :key="name" role="tab" :tabindex="tab===name ? 0 : -1" :aria-selected="tab===name" @click="tab=name">{{ name }}</button>
        </div>
        <button class="note-icon" aria-label="关闭助手" @click="toggleAssistant">×</button>
      </div>
      <div v-if="error" role="alert" class="alert alert-danger">{{ error }}</div>
      <section v-show="tab==='AI 助手'" role="tabpanel">
        <p class="small text-muted">操作前会保存当前笔记。AI 结果由你选择是否采用。</p>
          <div class="d-flex flex-wrap gap-2"><button class="btn btn-sm btn-outline-primary" :disabled="!!action || saving" @click="runAi('map')">一键转导图</button><button class="btn btn-sm btn-primary" :disabled="!!action || saving" @click="runAi('mindmap')">AI 生成导图</button><button class="btn btn-sm btn-outline-primary" :disabled="!!action || saving" @click="runAi('summary')">生成摘要</button><button class="btn btn-sm btn-outline-primary" :disabled="!!action || saving" @click="runAi('tags')">建议标签</button><span v-if="action" class="small text-muted align-self-center">处理中…</span></div>
          <div class="flashcard-actions d-flex flex-wrap align-items-center gap-2 mt-2">
            <button type="button" class="btn btn-sm btn-outline-primary" :disabled="!!action || saving" @click="runAi('flashcards')">生成闪卡</button>
            <RouterLink v-if="activeId" :to="{name:'flashcards',query:{note_id:activeId}}" class="btn btn-sm btn-outline-secondary">查看复习闪卡</RouterLink>
            <small v-if="flashcardSaved" role="status">已添加 {{ flashcardSaved }} 张闪卡。</small>
          </div>
          <div v-if="ai" class="mt-3 p-3 bg-light rounded"><p class="small text-muted mb-2">{{ ai.engine === 'api' ? '真实 API' : '本地规则引擎' }} <span v-if="ai.engine === 'local'">· {{ {no_key:'未配置 Key', timeout:'远程调用超时', auth_error:'Key 无效或已失效', api_error:'远程调用失败', invalid_response:'远程结果无效', api_busy:'远程请求繁忙'}[ai.reason] }}</span><span v-if="ai.input_truncated"> · 已截取前 10,000 字符</span></p><template v-if="ai.summary"><p class="text-break">{{ ai.summary }}</p><button class="btn btn-sm btn-outline-secondary" @click="copySummary">复制摘要</button></template><template v-else><div class="d-flex flex-wrap gap-3 mb-2"><label v-for="tag in ai.tags" :key="tag" class="form-check"><input v-model="chosenTags" class="form-check-input" type="checkbox" :value="tag" />{{ tag }}</label></div><p v-if="!ai.tags.length" class="small text-muted">没有匹配的候选标签。</p><button v-else class="btn btn-sm btn-primary" :disabled="!chosenTags.length || saving" @click="adoptTags">合并选中标签</button></template></div>
          <div v-if="aiMap" class="mt-3 p-3 bg-light rounded"><p class="small text-muted mb-2">{{ aiMap.engine === 'api' ? '真实 API' : '本地规则引擎' }} <span v-if="aiMap.engine === 'local'">· {{ {no_key:'未配置 Key', timeout:'远程调用超时', auth_error:'Key 无效或已失效', api_error:'远程调用失败', invalid_response:'远程结果无效', api_busy:'远程请求繁忙'}[aiMap.reason] }}</span><span v-if="aiMap.input_truncated"> · 已截取前 10,000 字符</span></p><p class="small text-muted">可以先拖动、编辑和删除节点，再保存为独立导图。</p><MindmapEditor :key="`${activeId}-ai-map`" v-model="aiMap.map_json" @error="error=$event" /><div class="d-flex flex-wrap gap-2 mt-3"><button class="btn btn-sm btn-primary" :disabled="!!action || saving" @click="adoptAiMap">保存为新导图</button><button class="btn btn-sm btn-outline-secondary" :disabled="!!action" @click="aiMap=null">放弃</button></div></div>
      </section>
      <section v-show="tab==='关联'" role="tabpanel">
        <NoteBacklinks v-if="activeId" :key="activeId" :note-id="activeId" :revision="linkRevision" @open-note="select" />
        <div class="zh-card p-3 mt-3"><h2 class="h6">关联待办</h2><form class="input-group input-group-sm mb-3" @submit.prevent="addTodo"><input v-model="todoTitle" class="form-control" placeholder="从这篇笔记创建待办" maxlength="200" /><button class="btn btn-outline-primary" :disabled="saving">创建待办</button></form><div v-for="todo in todos" :key="todo.id" class="d-flex justify-content-between mb-2"><span>{{ todo.done ? '✓' : '○' }} {{ todo.title }}</span><RouterLink :to="`/todos?id=${todo.id}`">查看待办</RouterLink></div><p v-if="!todos.length" class="small text-muted mb-0">尚无关联待办。</p><h2 class="h6 mt-3">关联导图</h2><div v-for="map in maps" :key="map.id"><RouterLink :to="`/mindmaps?id=${map.id}`">{{ map.title }}</RouterLink></div><p v-if="!maps.length" class="small text-muted mb-0">尚无关联导图。</p></div>
      </section>
    </aside>
    </div>
    <FlashcardPreview v-if="flashcardPreview" :note-id="flashcardPreview.noteId" :result="flashcardPreview.result"
      @close="flashcardPreview=null" @saved="savedFlashcards" />
    <input ref="noteFile" type="file" hidden aria-label="导入 Markdown 或 HTML" accept=".md,.markdown,.html,.htm,text/markdown,text/html,text/plain" @change="importNote">
    <NoteHistoryModal v-if="showHistory && activeId" :note-id="activeId" :can-restore="!dirty && !saving && !detailLoading" :restore="restoreRevision" @close="showHistory=false" />
    <TemplatePickerModal v-if="showTemplates" :draft="blank ? undefined : draft" @apply="applyTemplate" @close="showTemplates=false" />
    <AppDialog ref="dialog" />
  </div>
</template>

<style scoped>
.list-top, .write-bar, .assistant-head, .desktop-actions, .mobile-actions { display:flex; align-items:center; gap:6px; }
.list-top { justify-content:space-between; padding:12px 10px 8px; flex-wrap:wrap; }
.list-top strong { font-size:16px; }
.list-top .btn, .list-controls .btn { padding:5px 7px; font-size:13px; }
.list-controls { padding:0 10px 10px; border-bottom:1px solid var(--zh-line); }
.list-controls form { background:var(--zh-field); border-radius:12px; border:1px solid var(--zh-line); overflow:hidden; }
.list-controls form :is(input,button) { background:transparent; color:var(--zh-ink); border:0; }
.list-controls form:focus-within { border-color:var(--zh-brand); }
.list-controls .zh-chip { margin-top:4px; }
.note-filters { padding-top:8px; max-height:29dvh; overflow:auto; }
.zh-pane-list .note-row { margin:4px 8px; padding:7px 10px 10px; }
.note-row.active :is(.note-preview,.meta) { color:var(--zh-action-ink); }
.note-row .meta { display:flex; align-items:center; gap:6px; flex-wrap:nowrap; white-space:nowrap; overflow:hidden; }
.note-row .meta .zh-chip { overflow:hidden; text-overflow:ellipsis; padding:2px 7px; font-size:11px; }
.note-preview { display:-webkit-box; -webkit-box-orient:vertical; -webkit-line-clamp:2; overflow:hidden; overflow-wrap:anywhere; color:var(--zh-ink-soft); margin:1px 0 6px; font-size:13px; line-height:1.55; }
.note-workspace { display:flex; flex:1; min-width:0; position:relative; container-type:inline-size; }
.zh-pane-editor { background:transparent; padding:0 10px 32px; }
.write-bar, .write-paper { max-width:780px; margin:auto; }
.write-bar { position:sticky; top:0; padding:6px 0; min-height:54px; z-index:6; background:var(--zh-glass-strong); border-radius:14px; backdrop-filter:blur(18px); }
.write-bar small { color:var(--zh-ink-soft); font-size:12px; margin-inline:10px auto; }
.write-bar > .btn { margin-right:8px; }
.desktop-actions { order:-1; margin-left:8px; }
.note-icon, .assistant-head button { border:0; border-radius:10px; background:transparent; color:var(--zh-brand-dark); display:inline-flex; align-items:center; justify-content:center; gap:4px; min-height:38px; min-width:36px; font-size:14px; }
.note-icon:hover, .note-icon[aria-expanded=true], .assistant-head [aria-selected=true] { background:var(--zh-brand-light); }
.back-icon { transform:rotate(180deg); }
.write-more { position:absolute; right:4px; top:100%; display:grid; gap:10px; background:var(--zh-solid); border:1px solid var(--zh-line); padding:14px; border-radius:14px; width:min(280px,100%); max-height:68dvh; overflow:auto; box-shadow:var(--zh-shadow); }
.write-paper { padding:12px 6px; }
.write-paper input[aria-label=笔记标题] { background:transparent; font-size:clamp(24px,3vw,32px); line-height:1.35; }
.write-meta { display:grid; grid-template-columns: minmax(0,1fr) minmax(0,2fr); gap:10px; margin-bottom:16px; }
.write-meta :is(select,input) { border:0; background-color:var(--zh-field); border-radius:18px; padding-left:12px; }
.write-paper :deep(.ql-toolbar.ql-snow) { position:sticky; top:54px; z-index:4; border:0; background:var(--zh-solid); border-radius:12px; }
.write-paper :deep(.ql-container.ql-snow) { background:transparent; border:0; height:auto; }
.write-paper :deep(.ql-editor) { padding:20px 4px 18dvh; overflow:visible; height:auto; min-height:50dvh; overflow-wrap:anywhere; }
.write-paper :deep(.ql-editor.ql-blank::before) { left:4px; }
.note-assistant { position:absolute; z-index:10; inset:0 0 0 auto; width:min(320px,100%); overflow:auto; overscroll-behavior:contain; background:var(--zh-solid); border:1px solid var(--zh-line); border-radius:16px; padding:0 14px 20px; box-shadow:var(--zh-shadow); }
.assistant-head { justify-content:space-between; position:sticky; top:0; padding:10px 0; background:var(--zh-solid); z-index:2; }
.assistant-head .note-icon { font-size:24px; }
.assistant-head [role=tab] { padding-inline:14px; }
.flashcard-actions .btn { display:inline-flex; align-items:center; justify-content:center; white-space:nowrap; }
.note-assistant :deep(.zh-card) { padding:12px!important; box-shadow:none; }
.note-workspace.has-map .note-assistant { width:100%; }
@container (min-width:880px) {
  .note-workspace:not(.has-map) .note-assistant { position:static; flex:0 0 320px; }
}
@container (max-width:559px) {
  .desktop-actions { order:1; }
  .write-bar { flex-wrap:wrap; }
  .write-bar .note-icon span { display:none; }
}
@media (max-width:559px) {
  .desktop-actions { order:1; }
  .write-bar { flex-wrap:wrap; }
  .write-bar .note-icon span { display:none; }
}
@media (max-width:991.98px) {
  /* 旧版 WebView 会让 fixed 助手相对整篇长笔记定位，窄屏改用视口。 */
  .note-workspace { flex:none; container-type:normal; }
  .zh-pane-editor { padding:0 2px 18px; overflow:visible; }
  .note-assistant { position:fixed; inset:8dvh 0 0 auto; z-index:1060; }
  .personal-note-list .note-workspace { display:none; }
  :global(html .is-personal.zh-workbench:has(.personal-note-editing)) { padding:env(safe-area-inset-top,0px) 8px env(safe-area-inset-bottom,0px)!important; gap:0; }
  :global(.is-personal.zh-workbench:has(.personal-note-editing) .zh-sidebar) { display:none; }
  .personal-note-editing .write-bar { border-radius:0; gap:1px; flex-wrap:nowrap; padding-block:3px; min-height:50px; }
  .personal-note-editing .write-bar small { margin-left:2px; overflow:hidden; white-space:nowrap; text-overflow:ellipsis; }
  .personal-note-editing .write-bar > .btn { margin-right:0; flex:none; }
  .personal-note-editing .note-icon { min-width:40px; min-height:44px; }
  .personal-note-editing .write-paper { padding:10px 4px; }
  .personal-note-editing .write-paper :deep(.ql-toolbar.ql-snow) { top:50px; padding:4px; }
  .personal-note-editing .write-paper :deep(.ql-formats) { margin-right:2px; }
  .personal-note-editing .write-paper :deep(.ql-picker:is(.ql-header,.ql-size)) { width:74px; }
  .personal-note-editing .write-paper :deep(.ql-container.ql-snow) { background:transparent; }
  .personal-note-editing .write-paper :deep(.ql-editor) { padding:16px 6px 22dvh; }
  .personal-note-editing .write-meta { margin-bottom:10px; }
  .personal-note-editing .write-bar { background:var(--zh-solid); }
  .sheet-shade { position:fixed; inset:0; z-index:1050; background:#17292059; }
  .note-assistant[data-overlay-layer=sheet] { inset:auto 0 0; width:100%; max-height:80dvh; border-radius:22px 22px 0 0; padding-bottom:calc(20px + env(safe-area-inset-bottom,0px)); }
  :global(body:has(.sheet-shade)) { overflow:hidden; }
}
@media (max-height:480px) and (max-width:991.98px) {
  .personal-note-editing .write-paper :deep(.ql-toolbar.ql-snow) { max-height:84px; overflow:auto; }
}

.zh-note-open {
  min-width: 0;
  max-width: 100%;
  border: 0;
  padding: 0.2rem 0;
  color: inherit;
  background: transparent;
  font: inherit;
  font-weight: 700;
  text-align: start;
}
.zh-note-open:focus-visible,
.zh-chip-btn:focus-visible,
.zh-tag-del:focus-visible {
  outline: 2px solid var(--zh-brand);
  outline-offset: 2px;
}
.zh-note-check { display: inline-grid; flex: 0 0 auto; place-items: center; }
@media (max-width: 991.98px) {
  .zh-panes .zh-pane-list { max-height: none; }
  .zh-pane-list-body { max-height: 48dvh; }
  .personal-note-list .zh-pane-list-body { max-height: none; }
}
@media (pointer: coarse) {
  .zh-note-check { min-width: 44px; min-height: 44px; }
  .zh-note-check .form-check-input { min-height: 0; }
}
</style>
