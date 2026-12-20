<script setup>
import { ref,watch } from 'vue'
import { exportNote } from '../utils/noteTransfer'

const props=defineProps({draft:{type:Object,required:true}})
const busy=ref(false), error=ref(''), status=ref('')
watch(() => props.draft.title,() => {status.value='';error.value=''})
async function download(format) {
  busy.value=true;error.value='';status.value=''
  try {
    const saved=await exportNote(props.draft,format)
    if(saved) status.value=format==='pdf' ? '已打开打印面板，可选择另存为 PDF。' : '文件已导出。'
  } catch(e) { error.value=e.message }
  finally { busy.value=false }
}
</script>

<template>
  <details class="small">
    <summary>导出笔记</summary>
    <div class="d-flex flex-wrap gap-2 mt-2">
      <button type="button" class="btn btn-sm btn-outline-secondary" :disabled="busy" @click="download('md')">导出 Markdown</button>
      <button type="button" class="btn btn-sm btn-outline-secondary" :disabled="busy" @click="download('html')">导出 HTML</button>
      <button type="button" class="btn btn-sm btn-outline-secondary" :disabled="busy" @click="download('pdf')">导出 PDF</button>
    </div>
    <p v-if="error" class="text-danger mb-0" role="alert">{{ error }}</p>
    <p v-if="status" class="text-muted mb-0" role="status">{{ status }}</p>
  </details>
</template>
