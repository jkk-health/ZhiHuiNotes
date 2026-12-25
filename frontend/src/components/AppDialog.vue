<script setup>
// 弹窗用于未保存提示等确认场景
import { nextTick, onBeforeUnmount, ref } from 'vue'
const state = ref(null)
const input = ref(null)
const panel = ref(null)
let resolve
let previousFocus
function open(options) {
  if (resolve) resolve(null)
  previousFocus = document.activeElement
  state.value = { type: 'confirm', value: '', ...options }
  nextTick(() => (input.value || panel.value?.querySelector('button') || panel.value)?.focus())
  return new Promise((r) => { resolve = r })
}
function close(value) {
  state.value = null
  const done = resolve
  resolve = null
  done?.(value)
  nextTick(() => { if (previousFocus?.isConnected) previousFocus.focus() })
}
function trapFocus(event) {
  if (event.key !== 'Tab') return
  const elements = [...panel.value.querySelectorAll('button:not(:disabled),input:not(:disabled),[tabindex="0"]')].filter(element => element.getClientRects().length)
  if (!elements.length) { event.preventDefault(); return }
  const first=elements[0], last=elements.at(-1)
  if (event.shiftKey && (document.activeElement === first || document.activeElement === panel.value)) { event.preventDefault(); last.focus() }
  else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus() }
}
onBeforeUnmount(() => { if (resolve) close(null) })
defineExpose({ open })
</script>
<template>
  <Teleport to="body"><div v-if="state" class="zh-dialog-mask" @click.self="close(null)" @keydown.esc="close(null)">
    <section ref="panel" class="zh-dialog" role="dialog" aria-modal="true" aria-labelledby="dialog-title" tabindex="-1" @keydown="trapFocus">
      <h2 id="dialog-title" class="h5">{{ state.title }}</h2>
      <p class="text-muted text-break" style="white-space: pre-line">{{ state.message }}</p>
      <input v-if="state.type === 'prompt'" ref="input" v-model="state.value" class="form-control" :placeholder="state.label" maxlength="200" @keyup.enter="close(state.value)" />
      <div class="d-flex justify-content-end gap-2 mt-3">
        <button v-if="state.type !== 'alert'" class="btn btn-outline-secondary" @click="close(null)">取消</button>
        <button v-if="state.type === 'unsaved'" class="btn btn-outline-danger" @click="close('discard')">放弃修改</button>
        <button class="btn btn-primary" @click="close(state.type === 'prompt' ? state.value : state.type === 'unsaved' ? 'save' : true)">{{ state.type === 'unsaved' ? '保存并继续' : '确定' }}</button>
      </div>
    </section>
  </div></Teleport>
</template>
<style>
.zh-dialog-mask { position:fixed; inset:0; background:#415e554a; z-index:1080; display:flex; align-items:center; justify-content:center; padding:20px; backdrop-filter:blur(6px); -webkit-backdrop-filter:blur(6px); }
.zh-dialog { width:min(460px,94vw); background:rgba(255,255,255,.94); color:var(--zh-ink); padding:28px; border-radius:24px; box-shadow:0 20px 70px #304d3926; }
</style>
