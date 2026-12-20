<script setup>
import {onBeforeUnmount,onMounted,ref} from 'vue'
import * as echarts from 'echarts/core'
import {HeatmapChart} from 'echarts/charts'
import {CalendarComponent,TooltipComponent,VisualMapComponent} from 'echarts/components'
import {CanvasRenderer} from 'echarts/renderers'

echarts.use([HeatmapChart,CalendarComponent,TooltipComponent,VisualMapComponent,CanvasRenderer])
const props=defineProps({days:{type:Array,required:true}})
const canvas=ref(null)
let chart, observer

function render() {
  const css=getComputedStyle(document.documentElement)
  const color=name => css.getPropertyValue(name).trim()
  const ink=color('--zh-ink'), subtle=color('--zh-ink-soft'), field=color('--zh-field')
  const days=props.days
  chart.setOption({
    animation:false,
    calendar:{range:[days[0].date,days.at(-1).date],left:31,right:7,top:33,cellSize:['auto',17],
      splitLine:{show:false},itemStyle:{color:field,borderColor:color('--zh-line'),borderWidth:1},
      yearLabel:{show:false},monthLabel:{nameMap:'cn',color:subtle},dayLabel:{firstDay:1,nameMap:'cn',color:subtle}},
    visualMap:{type:'continuous',min:0,max:Math.max(1,...days.map(day => day.count)),
      orient:'horizontal',bottom:2,left:'center',itemWidth:10,itemHeight:85,
      text:['多','少'],textStyle:{color:subtle},inRange:{color:[field,color('--zh-brand-light'),color('--zh-brand')]}},
    tooltip:{position:'top',renderMode:'richText',confine:true,backgroundColor:color('--zh-solid'),borderColor:color('--zh-line'),
      textStyle:{color:ink},formatter:({value}) => value[0]+'  ·  '+value[1]+' 项活动'},
    series:[{type:'heatmap',coordinateSystem:'calendar',data:days.map(day => [day.date,day.count])}],
  },true)
}

onMounted(() => {
  chart=echarts.init(canvas.value)
  render()
  observer=new ResizeObserver(() => chart.resize())
  observer.observe(canvas.value)
  window.addEventListener('zh-theme-change',render)
})
onBeforeUnmount(() => {
  observer?.disconnect()
  window.removeEventListener('zh-theme-change',render)
  chart?.dispose()
})
</script>

<template>
  <div ref="canvas" class="dashboard-heatmap" role="img"
    :aria-label="'近 90 天活跃热力图，'+days.filter(day => day.count>0).length+' 天有记录'" />
</template>

<style scoped>
.dashboard-heatmap { width:100%; height:203px; }
</style>
