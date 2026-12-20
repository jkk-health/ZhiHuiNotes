<script setup>
defineProps({name:{type:String,default:'note'}})
const shapes={
  assistant:['M10 4c1 6 2 7 8 8-6 1-7 2-8 8-1-6-2-7-8-8 6-1 7-2 8-8Z','M19 2v6m-3-3h6M19 17v4m-2-2h4'],
  more:['M5 11a1 1 0 1 0 0 2 1 1 0 1 0 0-2M12 11a1 1 0 1 0 0 2 1 1 0 1 0 0-2M19 11a1 1 0 1 0 0 2 1 1 0 1 0 0-2'],
  dashboard:['M3 3h7v9H3zM14 3h7v5h-7zM3 16h7v5H3zM14 12h7v9h-7z'],
  flashcards:['M7 8h14v12H7zM17 5H4a1 1 0 0 0-1 1v10','M11 12h6m-6 4h3'],
  graph:['M12 2a3 3 0 1 0 0 6 3 3 0 0 0 0-6M5 15a3 3 0 1 0 0 6 3 3 0 0 0 0-6M19 15a3 3 0 1 0 0 6 3 3 0 0 0 0-6','M10.5 7.6l-4 7.8m7-7.8 4 7.8M8 18h8'],
  search:['M10 3a7 7 0 1 0 0 14 7 7 0 0 0 0-14M15 15l6 6'],
  sidebarCollapse:['M3 4h18v16H3zM9 4v16m8-11-3 3 3 3'],
  sidebarExpand:['M3 4h18v16H3zM9 4v16m5-11 3 3-3 3'],
  logout:['M11 4H4v16h7M9 12h12m-5-5 5 5-5 5'],
  chevronRight:['m9 6 6 6-6 6'],
  note:['M6 3h12v18H6z','M9 7h6M9 11h6M9 15h4'],
  todo:['M5 4h14v16H5z','m8 12 3 3 5-6'],
  study:['M12 5C9 3 5 3 3 4v15c3-1 6-1 9 1 3-2 6-2 9-1V4c-2-1-6-1-9 1v15','M6 8h3M15 8h3'],
  mindmap:['M8 12h6m0 0V6h4m-4 6v6h4','M3 10h5v4H3zM18 4h3v4h-3zM18 16h3v4h-3z'],
  bills:['M3 6h18v14H3zM3 6l14-3v3','M16 11h5v5h-5z'],
  tools:['M4 7h16v13H4zM8 7V4h8v3M4 12h16M10 11h4v3h-4z'],
  settings:['M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8','M12 3v2m0 14v2M3 12h2m14 0h2M5.6 5.6 7 7m10 10 1.4 1.4M5.6 18.4 7 17m10-10 1.4-1.4'],
  pin:['M9 3h6l-1 6 4 4H6l4-4-1-6Z','M12 13v8'],
  star:['m12 3 2.8 5.8 6.4.9-4.6 4.5 1.1 6.3-5.7-3-5.7 3 1.1-6.3-4.6-4.5 6.4-.9L12 3Z'],
  arrow:['M5 12h14m-6-6 6 6-6 6'],
  user:['M12 3a4 4 0 1 0 0 8 4 4 0 0 0 0-8','M4 21v-2a8 8 0 0 1 16 0v2'],
}
</script>
<template><svg class="zh-app-icon" viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><path v-for="(shape,index) in shapes[name] || shapes.note" :key="index" :d="shape" /></svg></template>
