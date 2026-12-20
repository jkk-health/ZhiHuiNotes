<script setup>
// 所见即所得编辑器（Quill）：用户直接打字，不再手写 Markdown 语法。
// 对外：v-model 收富文本 HTML；@text-change 抛纯文本（给全文搜索当副本）。
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import Quill from 'quill'
import 'quill/dist/quill.snow.css'
import DOMPurify from 'dompurify'
import { isNative, isPersonal, nativeStore } from '../personal/platform'

const props = defineProps({
  modelValue: { type: String, default: '' },
})
const emit = defineEmits(['update:modelValue', 'text-change', 'alert'])

const host = ref(null)
let quill = null
defineExpose({ focus: () => quill?.focus({preventScroll:true}) })
let syncing = false // true = 程序在写入内容，此时不要把变更回抛给父组件（防死循环）
const contextMenu = ref(null)
let savedRange = null
let selectionTimer = 0

const MAX_IMAGE_BYTES = 2 * 1024 * 1024 // 单图上限 2MB（base64 内嵌，再大笔记会很肥）

const TOOLBAR = [
  [{ header: [1, 2, 3, false] }],
  [{ size: ['small', false, 'large', 'huge'] }],
  ['bold', 'italic', 'underline', 'strike'],
  [{ color: [] }, { background: [] }],
  [{ list: 'ordered' }, { list: 'bullet' }],
  [{ align: [] }],
  ['blockquote', 'code-block'],
  ['link', 'image'],
  ['clean'],
]

// ---------------------------------------------------------- 插入图片 --
// 图片转 base64 直接内嵌进正文（不依赖后端上传接口）
function pickImage() {
  const input = document.createElement('input')
  input.type = 'file'
  input.accept = 'image/*'
  input.onchange = () => {
    const file = input.files && input.files[0]
    if (!file) return
    if (file.size > MAX_IMAGE_BYTES) {
      // 走自定义模态框（@alert），不能用原生 window.alert：
      // 原生同步对话框关闭后 Quill 编辑器会失去焦点恢复能力，表现为“卡死不能输入”
      emit('alert', `图片不能超过 2MB，当前 ${(file.size / 1024 / 1024).toFixed(1)}MB`)
      return
    }
    const reader = new FileReader()
    reader.onload = () => {
      const range = quill.getSelection(true)
      quill.insertEmbed(range.index, 'image', reader.result, 'user')
      quill.setSelection(range.index + 1)
    }
    reader.readAsDataURL(file)
  }
  input.click()
}

// ---------------------------------------------------------- 工具栏中文化 --
const LABELS = {
  'ql-size': { '': '正常', small: '小', large: '大', huge: '特大' },
  'ql-header': { '': '正文', 1: '标题 1', 2: '标题 2', 3: '标题 3' },
  'ql-align': { '': '左对齐', center: '居中', right: '右对齐', justify: '两端对齐' },
}

const TITLES = {
  'ql-bold': '加粗',
  'ql-italic': '斜体',
  'ql-underline': '下划线',
  'ql-strike': '删除线',
  'ql-color': '字体颜色',
  'ql-background': '背景色',
  'ql-blockquote': '引用',
  'ql-code-block': '代码块',
  'ql-link': '插入链接',
  'ql-image': '插入图片',
  'ql-clean': '清除格式',
}

function localizeToolbar(root) {
  Object.entries(LABELS).forEach(([cls, map]) => {
    root.querySelectorAll(`select.${cls} option`).forEach((opt) => {
      if (opt.value in map) opt.textContent = map[opt.value]
    })
  })
  Object.entries(TITLES).forEach(([cls, title]) => {
    root.querySelector(`button.${cls}`)?.setAttribute('title', title)
  })
  root.querySelector('.ql-color')?.setAttribute('title', '字体颜色')
  root.querySelector('.ql-background')?.setAttribute('title', '背景色')
  Object.entries(LABELS).forEach(([cls, map]) => {
    root.querySelectorAll(`.${cls} .ql-picker-item, .${cls} .ql-picker-label`).forEach((item) => {
      const value = item.getAttribute('data-value') || ''
      if (value in map) item.setAttribute('data-label', map[value])
    })
  })
}

function isTouchLayout() {
  return window.matchMedia('(max-width: 767px), (pointer: coarse)').matches
}

function positionMenu(x, y, touch = false, aboveY = null) {
  const width = touch ? Math.min(360, window.innerWidth - 16) : 232
  const height = touch ? 184 : 324
  if (touch && y + height > window.innerHeight - 8 && aboveY !== null) y = aboveY - height - 8
  contextMenu.value = {
    x: Math.max(8, Math.min(x, window.innerWidth - width - 8)),
    y: Math.max(8, Math.min(y, window.innerHeight - height - 8)),
    touch,
  }
}

function openContextMenu(event) {
  if (!quill || !host.value?.contains(event.target)) return
  const touch = isTouchLayout()
  if (!touch) event.preventDefault()
  const range = quill.getSelection() || savedRange
  savedRange = range ? { index: range.index, length: range.length } : null
  let x = event.clientX, y = event.clientY
  let aboveY = null
  if (touch) {
    const selection = window.getSelection()
    const rect = selection?.rangeCount ? selection.getRangeAt(0).getBoundingClientRect() : null
    x = rect?.left ?? x
    y = rect?.bottom ?? y
    aboveY = rect?.top ?? null
  }
  positionMenu(x, y, touch, aboveY)
}

function onSelectionChange(range) {
  if (!quill) return
  const current = range || quill.getSelection()
  if (current) savedRange = { index: current.index, length: current.length }
  if (!isTouchLayout()) return
  clearTimeout(selectionTimer)
  selectionTimer = window.setTimeout(() => {
    const range = quill?.getSelection()
    if (!range || range.length < 1) {
      if (contextMenu.value?.touch) closeContextMenu()
      return
    }
    savedRange = { index: range.index, length: range.length }
    const selection = window.getSelection()
    const rect = selection?.rangeCount ? selection.getRangeAt(0).getBoundingClientRect() : null
    if (rect) positionMenu(rect.left, rect.bottom, true, rect.top)
  }, 180)
}

function closeContextMenu() {
  contextMenu.value = null
}

function onDocumentPointerDown(event) {
  if (!event.target.closest?.('.zh-editor-context-menu') && !host.value?.contains(event.target)) closeContextMenu()
}

function onDocumentKeyDown(event) {
  if (event.key === 'Escape') closeContextMenu()
}

function onViewportChange() {
  closeContextMenu()
}

async function copySelection(cut = false) {
  const range = contextMenu.value && savedRange
  if (!range?.length) return
  const text = quill.getText(range.index, range.length)
  let copied = false
  try {
    if (isNative) await nativeStore.copyText({ text })
    else await navigator.clipboard.writeText(text)
    copied = true
  } catch {
    const scratch = document.createElement('textarea')
    scratch.value = text
    scratch.style.position = 'fixed'
    scratch.style.opacity = '0'
    document.body.append(scratch)
    scratch.select()
    try { copied = document.execCommand('copy') } finally { scratch.remove() }
  }
  if (cut && copied) quill.deleteText(range.index, range.length, 'user')
  if (!copied) emit('alert', '无法访问剪贴板，请使用设备的复制操作。')
  closeContextMenu()
}

function applyContextAction(action) {
  if (action === 'copy') return copySelection()
  if (action === 'cut') return copySelection(true)
  const range = savedRange
  if (action === 'selectAll') {
    quill.setSelection(0, Math.max(0, quill.getLength() - 1), 'user')
    savedRange = quill.getSelection()
    closeContextMenu()
    return
  }
  if (!range?.length) return
  if (action === 'clean') quill.removeFormat(range.index, range.length, 'user')
  else {
    const current = quill.getFormat(range.index, range.length)
    quill.formatText(range.index, range.length, action, !current[action], 'user')
  }
  closeContextMenu()
}

// ---------------------------------------------------------- 内容读写 --

function setHtml(html) {
  if (!quill) return
  const hadFocus=quill.hasFocus()
  syncing = true
  quill.setText('')
  quill.clipboard.dangerouslyPasteHTML(0, DOMPurify.sanitize(html || ''), 'silent')
  if(isPersonal && !hadFocus) quill.blur()
  syncing = false
}

onMounted(() => {
  quill = new Quill(host.value, {
    theme: 'snow',
    placeholder: '像 Word 一样直接写：选中文字就能改字号、加粗、插图片…',
    modules: { toolbar: { container: TOOLBAR, handlers: { image: pickImage } } },
  })
  localizeToolbar(quill.getModule('toolbar').container)
  setHtml(props.modelValue)
  quill.history.clear() // 初次加载正文不属于用户编辑，不能随首次输入一起撤销。

  quill.root.addEventListener('contextmenu', openContextMenu)
  quill.on('selection-change', onSelectionChange)
  document.addEventListener('selectionchange', onSelectionChange)
  document.addEventListener('pointerdown', onDocumentPointerDown)
  document.addEventListener('keydown', onDocumentKeyDown)
  window.addEventListener('resize', onViewportChange)
  window.addEventListener('scroll', onViewportChange, true)

  quill.on('text-change', () => {
    if (syncing) return
    const html = quill.root.innerHTML
    const clean = DOMPurify.sanitize(html) // 存库前先消毒，挡掉脚本/事件属性
    emit('update:modelValue', clean === '<p><br></p>' ? '' : clean)
    emit('text-change', quill.getText())
  })
})

// 切换到另一篇笔记时，父组件换了 modelValue -> 灌进编辑器
watch(
  () => props.modelValue,
  (v) => {
    if (!quill || syncing) return
    if ((v || '') !== quill.root.innerHTML) setHtml(v)
  },
)

onBeforeUnmount(() => {
  clearTimeout(selectionTimer)
  quill?.root.removeEventListener('contextmenu', openContextMenu)
  quill?.off('selection-change', onSelectionChange)
  document.removeEventListener('selectionchange', onSelectionChange)
  document.removeEventListener('pointerdown', onDocumentPointerDown)
  document.removeEventListener('keydown', onDocumentKeyDown)
  window.removeEventListener('resize', onViewportChange)
  window.removeEventListener('scroll', onViewportChange, true)
  quill = null
})
</script>

<template>
  <!-- Quill 会在这里面自己插工具栏 + 编辑区 -->
  <div class="zh-rich">
    <div ref="host"></div>
    <div v-if="contextMenu" class="zh-editor-context-menu" :class="{touch: contextMenu.touch}" role="menu" aria-label="文本操作" :style="{left: `${contextMenu.x}px`, top: `${contextMenu.y}px`}">
      <button type="button" role="menuitem" :disabled="!savedRange?.length" @pointerdown.prevent @click="applyContextAction('cut')">剪切</button>
      <button type="button" role="menuitem" :disabled="!savedRange?.length" @pointerdown.prevent @click="applyContextAction('copy')">复制</button>
      <button type="button" role="menuitem" @pointerdown.prevent @click="applyContextAction('selectAll')">全选</button>
      <span class="separator" aria-hidden="true"></span>
      <button type="button" role="menuitem" :disabled="!savedRange?.length" @pointerdown.prevent @click="applyContextAction('bold')">加粗</button>
      <button type="button" role="menuitem" :disabled="!savedRange?.length" @pointerdown.prevent @click="applyContextAction('italic')">斜体</button>
      <button type="button" role="menuitem" :disabled="!savedRange?.length" @pointerdown.prevent @click="applyContextAction('underline')">下划线</button>
      <button type="button" role="menuitem" :disabled="!savedRange?.length" @pointerdown.prevent @click="applyContextAction('strike')">删除线</button>
      <button type="button" role="menuitem" :disabled="!savedRange?.length" @pointerdown.prevent @click="applyContextAction('clean')">清除格式</button>
    </div>
  </div>
</template>

<style>
/* 注意：Quill 的节点是运行时生成的，scoped 样式打不到，只能用全局 */
.zh-rich .ql-toolbar.ql-snow {
  border-color: #e4e9eb;
  border-radius: 8px 8px 0 0;
  background: #fbfcfc;
}

.zh-rich .ql-container.ql-snow {
  border-color: #e4e9eb;
  border-radius: 0 0 8px 8px;
  background: #fff;
  font-family: 'Segoe UI', 'PingFang SC', 'Microsoft YaHei', system-ui, sans-serif;
}

.zh-rich .ql-editor {
  min-height: 52vh;
  font-size: 1rem;
  line-height: 1.8;
  color: #1f2933;
  -webkit-user-select: text;
  user-select: text;
  -webkit-touch-callout: default;
}

.zh-editor-context-menu {
  position: fixed;
  z-index: 1090;
  display: grid;
  width: 232px;
  padding: 6px;
  gap: 2px;
  border: 1px solid var(--zh-line);
  border-radius: 12px;
  background: var(--zh-glass-strong);
  color: var(--zh-ink);
  box-shadow: 0 10px 30px rgba(26, 49, 37, .18);
  -webkit-backdrop-filter: blur(20px) saturate(125%);
  backdrop-filter: blur(20px) saturate(125%);
}

.zh-editor-context-menu button {
  min-height: 36px;
  padding: 6px 10px;
  border: 0;
  border-radius: 7px;
  background: transparent;
  color: inherit;
  text-align: left;
}

.zh-editor-context-menu button:hover:not(:disabled),
.zh-editor-context-menu button:focus-visible:not(:disabled) {
  outline: none;
  background: var(--zh-brand-light);
  color: var(--zh-brand-dark);
}

.zh-editor-context-menu button:disabled { opacity: .45; }
.zh-editor-context-menu .separator { height: 1px; margin: 3px 4px; background: var(--zh-line); }

@media (max-width: 767px), (pointer: coarse) {
  .zh-editor-context-menu.touch {
    width: min(360px, calc(100vw - 16px));
    grid-template-columns: repeat(3, minmax(0, 1fr));
    padding: 8px;
    gap: 4px;
    border-radius: 14px;
  }

  .zh-editor-context-menu.touch button {
    min-height: 42px;
    padding: 8px 6px;
    text-align: center;
  }

  .zh-editor-context-menu.touch .separator { display: none; }
}

.zh-rich .ql-editor.ql-blank::before {
  color: #9aa5b1;
  font-style: normal;
}

/* Quill 的字号是 class 控制的，这里定成中文阅读习惯的档位 */
.zh-rich .ql-size-small {
  font-size: 0.85rem;
}

.zh-rich .ql-size-large {
  font-size: 1.2rem;
}

.zh-rich .ql-size-huge {
  font-size: 1.5rem;
}

.zh-rich .ql-editor img {
  max-width: 100%;
  border-radius: 6px;
}
</style>
