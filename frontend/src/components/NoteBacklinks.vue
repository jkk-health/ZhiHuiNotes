<script setup>
import { ref,watch } from 'vue'
import { api } from '../api'

const props=defineProps({noteId:{type:Number,required:true},revision:{type:Number,required:true}})
defineEmits(['open-note'])
const expanded=ref(false), loading=ref(false), links=ref(null), error=ref('')
watch([expanded,() => props.revision],async ([open],_previous,onCleanup) => {
  if(!open) return
  let current=true
  onCleanup(() => {current=false})
  loading.value=true;error.value=''
  try {
    const result=await api.get(`/api/notes/${props.noteId}/backlinks`)
    if(current) links.value=result
  } catch(e) { if(current) error.value=e.message }
  finally { if(current) loading.value=false }
})
</script>

<template>
  <details class="zh-card p-3 mt-3" @toggle="expanded=$event.currentTarget.open">
    <summary>笔记双链与反向链接</summary>
    <p class="small text-muted mt-2 mb-2">在正文输入 <code>[[笔记标题]]</code>，保存后可跳转。</p>
    <p v-if="loading" role="status">正在加载链接…</p>
    <p v-else-if="error" class="alert alert-danger" role="alert">{{ error }}</p>
    <div v-else-if="links" class="row">
      <section class="col-sm-6">
        <h3 class="h6">链接到</h3>
        <p v-if="!links.outgoing.length && !links.unresolved.length" class="small text-muted">没有出链。</p>
        <ul v-else class="list-unstyled">
          <li v-for="item in links.outgoing" :key="item.id"><button type="button" class="btn btn-link p-0 text-break text-start" @click="$emit('open-note',item.id)">{{ item.title }}</button></li>
          <li v-for="item in links.unresolved" :key="item.title" class="small text-muted text-break">{{ item.title }} · {{ item.reason==='ambiguous' ? '存在同名笔记' : '未找到匹配笔记' }}</li>
        </ul>
      </section>
      <section class="col-sm-6">
        <h3 class="h6">链接自</h3>
        <p v-if="!links.incoming.length" class="small text-muted">没有反向链接。</p>
        <ul v-else class="list-unstyled">
          <li v-for="item in links.incoming" :key="item.id" class="mb-2">
            <button type="button" class="btn btn-link p-0 text-break text-start" @click="$emit('open-note',item.id)">{{ item.title }}</button>
            <p class="small text-muted text-break mb-0">{{ item.excerpt }}</p>
          </li>
        </ul>
      </section>
    </div>
  </details>
</template>
