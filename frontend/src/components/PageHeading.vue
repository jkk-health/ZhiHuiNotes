<script setup>
import AppIcon from './AppIcon.vue'
defineProps({ title:String, caption:String, icon:{type:String,default:'note'}, tone:{type:String,default:'mint'} })
</script>
<template>
  <header class="zh-page-heading">
    <div class="zh-page-heading-copy">
      <span class="zh-heading-symbol" :data-tone="tone"><AppIcon :name="icon" /></span>
      <div><h1>{{ title }}</h1><p v-if="caption">{{ caption }}</p></div>
    </div>
    <div v-if="$slots.default" class="zh-page-heading-actions"><slot /></div>
  </header>
</template>
