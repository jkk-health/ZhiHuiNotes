<script setup>
import { computed,onMounted,ref } from 'vue'
import { api } from '../api'

const props=defineProps({result:{type:Object,required:true},noteId:{type:Number,required:true}})
const emit=defineEmits(['close','saved'])
const panel=ref(null), selected=ref([]), busy=ref(false), error=ref('')
const allSelected=computed(() => selected.value.length===props.result.flashcards.length)
const reasons={no_key:'未配置 Key',timeout:'远程调用超时',auth_error:'Key 无效或已失效',
  api_error:'远程调用失败',invalid_response:'远程结果无效',api_busy:'远程请求繁忙'}

async function save() {
  if(busy.value || !selected.value.length) return
  busy.value=true;error.value=''
  try {
    const items=props.result.flashcards.filter((_,index) => selected.value.includes(index))
    const rows=await api.post('/api/flashcards',{note_id:props.noteId,items})
    emit('saved',rows.length)
  } catch(e) { error.value=e.message }
  finally { busy.value=false }
}

onMounted(() => panel.value.showModal())
</script>

<template>
  <dialog ref="panel" class="zh-dialog flashcard-preview" aria-labelledby="flashcard-preview-title"
    @close="emit('close')" @cancel.prevent="busy ? null : emit('close')">
    <h2 id="flashcard-preview-title" class="h5">闪卡预览</h2>
    <p class="small text-muted">
      {{ result.engine==='api' ? '远程生成' : '本地规则 · '+reasons[result.reason] }}
      <span v-if="result.input_truncated"> · 已截取前 10,000 字符</span>
    </p>
    <p v-if="error" class="alert alert-danger" role="alert">{{ error }}</p>
    <p v-if="!result.flashcards.length">未提取到问答。可以在正文中加入标题与说明，或使用「问题：答案」的写法。</p>
    <button v-if="result.flashcards.length>1" type="button" class="btn btn-sm btn-outline-secondary mb-2"
      :disabled="busy" @click="selected=allSelected ? [] : result.flashcards.map((_,index) => index)">
      {{ allSelected ? '取消全选' : '全选闪卡' }}
    </button>
    <ul v-if="result.flashcards.length" class="list-group mb-3">
      <li v-for="(card,index) in result.flashcards" :key="index" class="list-group-item">
        <label class="d-flex align-items-start gap-2">
          <input v-model="selected" type="checkbox" :value="index" :disabled="busy" class="form-check-input flex-shrink-0" :aria-label="'选择闪卡 '+card.front">
          <span class="text-break"><strong class="d-block">{{ card.front }}</strong><span class="flashcard-answer">{{ card.back }}</span></span>
        </label>
      </li>
    </ul>
    <div class="d-flex justify-content-end flex-wrap gap-2">
      <button type="button" class="btn btn-outline-secondary" :disabled="busy" @click="emit('close')">关闭</button>
      <button type="button" class="btn btn-primary" :disabled="busy || !selected.length" @click="save">
        {{ busy ? '正在保存…' : '保存所选闪卡' }}
      </button>
    </div>
  </dialog>
</template>

<style scoped>
.flashcard-preview { width:min(640px,calc(100% - 28px)); max-height:85dvh; overflow:auto; }
.flashcard-preview::backdrop { background:#415e5570; backdrop-filter:blur(5px); }
.flashcard-answer { white-space:pre-wrap; }
</style>
