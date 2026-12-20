<script setup>
defineProps({id:{type:String,required:true},title:{type:String,required:true},caption:{type:String,default:''},expanded:{type:Boolean,default:false}})
defineEmits(['toggle'])
</script>
<template>
  <div class="settings-group">
    <h2 class="settings-group-heading"><button :id="id+'-heading'" type="button" class="settings-group-trigger" :aria-label="'设置分组：'+title" :aria-expanded="expanded" :aria-controls="id+'-content'" @click="$emit('toggle')"><slot name="leading" /><span class="settings-group-copy"><span class="settings-group-title">{{ title }}</span><span class="settings-group-caption">{{ caption }}</span></span><svg class="settings-group-chevron" :class="{'is-open':expanded}" viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><path d="m9 5 7 7-7 7" /></svg></button></h2>
    <div v-show="expanded" :id="id+'-content'" class="settings-group-body" role="region" :aria-labelledby="id+'-heading'"><slot /></div>
  </div>
</template>
