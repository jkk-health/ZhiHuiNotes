<script setup>
// 知识图谱展示笔记之间的双链关系。
import { onBeforeUnmount, onMounted, ref, nextTick } from 'vue'
import { useRouter } from 'vue-router'
import * as echarts from 'echarts/core'
import { GraphChart } from 'echarts/charts'
import { CanvasRenderer } from 'echarts/renderers'
import { api } from '../api'
import PageHeading from '../components/PageHeading.vue'

echarts.use([GraphChart,CanvasRenderer])
const kinds={note:'笔记',tag:'标签',todo:'待办',mindmap:'导图'}
const colors=['--zh-brand','--zh-brand-dark','--zh-danger','--zh-ink-soft']
const router=useRouter(), graph=ref(null), canvas=ref(null), error=ref('')
let chart, observer, disposed=false

function open(node) {
  if(node.kind==='tag') return router.push({name:'notes',query:{tag:node.label}})
  return router.push({name:{note:'notes',todo:'todos',mindmap:'mindmaps'}[node.kind],query:{id:node.target_id}})
}

function render() {
  const css=getComputedStyle(document.documentElement)
  const ink=css.getPropertyValue('--zh-ink').trim()
  chart.setOption({
    animation:false,
    color:colors.map(color => css.getPropertyValue(color).trim()),
    series:[{
      type:'graph',layout:'none',roam:true,selectedMode:false,
      categories:Object.values(kinds).map(name => ({name})),
      data:graph.value.nodes.map((node,index) => {
        const angle=index*2.399963229728653, radius=Math.sqrt(index+1)*34
        return {...node,name:node.label,category:Object.keys(kinds).indexOf(node.kind),
          x:Math.cos(angle)*radius,y:Math.sin(angle)*radius,
          symbolSize:Math.max(11,Math.min(34,10+node.weight*3)),
          label:{show:graph.value.nodes.length<=24 && node.kind==='note',color:ink,position:'right',width:92,overflow:'truncate'}}
      }),
      links:graph.value.edges.map(edge => ({...edge,lineStyle:{type:edge.kind==='wikilink' ? 'solid' : 'dashed'}})),
      edgeSymbol:['none','arrow'],edgeSymbolSize:5,
      lineStyle:{color:ink,opacity:0.25},
      emphasis:{focus:'adjacency',label:{show:true,color:ink}},
    }],
  },true)
}

onMounted(async () => {
  try {
    graph.value=await api.get('/api/notes/graph')
    await nextTick()
    if(disposed || !graph.value.nodes.length) return
    chart=echarts.init(canvas.value)
    chart.on('click', event => { if(event.dataType==='node') open(event.data) })
    observer=new ResizeObserver(() => chart.resize())
    observer.observe(canvas.value)
    window.addEventListener('zh-theme-change',render)
    render()
  } catch(e) { error.value=e.message }
})
onBeforeUnmount(() => {
  disposed=true
  observer?.disconnect()
  chart?.dispose()
  window.removeEventListener('zh-theme-change',render)
})
</script>

<template>
  <section class="zh-module p-4">
    <PageHeading title="知识图谱" caption="查看笔记双链及其关联的标签、待办和导图。" icon="graph" tone="lilac" />
    <p v-if="error" class="alert alert-danger" role="alert">{{ error }}</p>
    <p v-else-if="!graph" role="status">正在加载图谱…</p>
    <p v-else-if="!graph.nodes.length" class="zh-card p-4">写下第一篇笔记后，可在这里查看图谱。</p>
    <template v-else>
      <div class="zh-card p-3">
        <p class="small text-muted mb-0">双链使用实线，标签、待办和导图关联使用虚线。</p>
        <div ref="canvas" class="graph-canvas" role="img" aria-label="知识图谱画布"></div>
      </div>
      <details class="zh-card p-3 mt-3">
        <summary>图谱节点（{{ graph.nodes.length }}）</summary>
        <ul class="list-unstyled mb-0 mt-2">
          <li v-for="node in graph.nodes" :key="node.id">
            <button type="button" class="btn btn-link text-break text-start" @click="open(node)">{{ kinds[node.kind] }} · {{ node.label }}</button>
          </li>
        </ul>
      </details>
    </template>
  </section>
</template>

<style scoped>
.graph-canvas { height: min(65dvh, 570px); min-height: 300px; }
</style>
