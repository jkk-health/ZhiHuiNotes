<script setup>
defineProps({value:{type:Object,required:true}})
function ink(color){const rgb=color.slice(1).match(/../g).map(v=>parseInt(v,16)/255);return rgb[0]*.2126+rgb[1]*.7152+rgb[2]*.0722>.55?'#2c6856':'#fff2da'}
</script>
<template>
  <span class="profile-avatar" :style="{background:value.background}" aria-hidden="true">
    <img v-if="value.image" :src="value.image" alt="" />
    <svg v-else viewBox="0 0 64 64" fill="none" :style="{color:value.color,'--avatar-ink':ink(value.color)}" focusable="false">
      <template v-if="value.preset==='cloud'"><path d="M16 49C8 49 4 44 4 38c0-6 4-11 10-12C16 18 22 14 30 14c9 0 15 5 17 13 8-1 13 4 13 11 0 6-5 11-12 11H16Z" fill="currentColor" /></template>
      <template v-else-if="value.preset==='cat'"><path d="M12 28 10 12l16 9c4-1 8-1 12 0l16-9-2 16c6 6 7 14 2 21-7 9-37 9-44 0-5-7-4-15 2-21Z" fill="currentColor" /><path d="m15 20 7 4m20 0 7-4" stroke="#a57c78" stroke-width="2" /></template>
      <template v-else-if="value.preset==='bunny'"><path d="M18 31c-9-16-7-28-1-27 6 1 9 10 10 23h10c1-13 4-22 10-23 6-1 8 11-1 27 14 19 1 29-14 29S4 50 18 31Z" fill="currentColor" /><path d="M19 13c2 4 3 8 3 12m23-12c-2 4-3 8-3 12" stroke="#dcaaaa" stroke-width="3" stroke-linecap="round" /></template>
      <template v-else><path d="M32 12c8-13 18-2 12 9 15-4 21 9 7 16 13 9 5 21-8 16-1 15-17 15-19 1-14 5-22-7-10-16C0 30 7 18 21 22 15 8 26 1 32 12Z" fill="currentColor" /><circle cx="32" cy="35" r="14" fill="#f5e6b7" /></template>
      <path d="M25 34v3m14-3v3m-12 5c3 3 7 3 10 0" stroke="var(--avatar-ink)" stroke-width="2.3" stroke-linecap="round" />
      <ellipse cx="20" cy="40" rx="3" ry="1.5" fill="#f3c6c0" /><ellipse cx="44" cy="40" rx="3" ry="1.5" fill="#f3c6c0" />
    </svg>
  </span>
</template>
