<script setup>
import { computed,onBeforeUnmount,onMounted,ref } from 'vue'
import { api } from '../api'
import { auth } from '../stores/auth'
import { appearance,applyAppearance,loadAppearance,saveAppearance } from '../stores/appearance'
import { defaultPreferences,validatePreferences } from '../personal/preferences'
import { prepareProfileImage } from '../utils/profileImage'
import { isNative,isPersonal,nativeStore } from '../personal/platform'
import { useUnsaved } from '../composables/useUnsaved'
import AppIcon from '../components/AppIcon.vue'
import AppDialog from '../components/AppDialog.vue'
import PageHeading from '../components/PageHeading.vue'
import ProfileAvatar from '../components/ProfileAvatar.vue'
import SettingsGroup from '../components/SettingsGroup.vue'
const copy=value=>JSON.parse(JSON.stringify(value))
const dialog=ref(null),input=ref(null),avatarInput=ref(null),backgroundInput=ref(null),tab=ref('personal'),busy=ref(false),error=ref(''),message=ref(''),key=ref(''),model=ref('deepseek-flash'),hasKey=ref(false)
const draft=ref(copy(defaultPreferences())),original=ref(copy(defaultPreferences())),loaded=ref(false)
const tabs = [
  {id:'personal', label:'个性化'},
  ...(isPersonal ? [{id:'data', label:'数据与备份'}] : []),
  {id:'ai', label:'AI 助手'},
]
function navigateTabs(event) {
  if (event.altKey || event.ctrlKey || event.metaKey) return
  const index = tabs.findIndex(item => item.id === tab.value)
  const next = {ArrowLeft:(index + tabs.length - 1) % tabs.length, ArrowRight:(index + 1) % tabs.length,
    Home:0, End:tabs.length - 1}[event.key]
  if (!Number.isInteger(next)) return
  event.preventDefault()
  tab.value = tabs[next].id
  event.currentTarget.querySelectorAll('[role=tab]')[next].focus()
}
const openGroup=ref('')
const toggleGroup=id=>{openGroup.value=openGroup.value===id?'':id}
const flat=v=>[v.displayName,v.theme,v.effects,v.compact,...Object.values(v.avatar),...Object.values(v.background)]
const dirty=computed(()=>loaded.value&&flat(draft.value).some((value,index)=>value!==flat(original.value)[index]))
useUnsaved(dirty,dialog,saveSettings,()=>{draft.value=copy(original.value);applyAppearance(original.value)})
const avatars={cloud:'云朵',cat:'小猫',bunny:'兔子',flower:'花朵'},themeLabels={light:'浅色',dark:'黑夜',eye:'护眼',system:'跟随系统'},backgroundLabels={mint:'薄荷',peach:'蜜桃',blue:'晴空',plain:'纯色'}
async function run(work) {error.value='';message.value='';busy.value=true;try {await work();return true}catch(e){error.value=e.message;return false}finally{busy.value=false}}
function preview(){try{applyAppearance(validatePreferences(draft.value))}catch(e){error.value=e.message}}
function chooseTheme(value){draft.value.theme=value;preview()}
function chooseAvatar(value){draft.value.avatar.preset=value;draft.value.avatar.image=''}
async function saveSettings(){return run(async()=>{const saved=await saveAppearance(draft.value);original.value=copy(saved);draft.value=copy(saved);message.value='个性化设置已保存。'})}
function discard(){draft.value=copy(original.value);applyAppearance(original.value);error.value='';message.value='已恢复已保存的设置。'}
async function photo(event,avatar){const file=event.target.files?.[0];if(file)await run(async()=>{const image=await prepareProfileImage(file,avatar,draft.value.avatar.background);if(avatar)draft.value.avatar.image=image;else{draft.value.background.image=image;preview()}message.value='图片已处理，点击保存个性化生效。'});event.target.value=''}
async function backup(){await run(async()=>{const json=JSON.stringify(await api.get('/api/personal/backup'),null,2);if(isNative){const result=await nativeStore.exportBackup({json});if(!result.cancelled)message.value='备份已保存到你选择的位置。'}else{const url=URL.createObjectURL(new Blob([json],{type:'application/json'})),link=document.createElement('a');link.href=url;link.download='智汇笔记备份-'+Date.now()+'.json';link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);message.value='备份文件已导出。'}})}
async function restore(json){if(new Blob([json]).size>64*1024*1024)throw new Error('备份文件不能超过64MB');const value=JSON.parse(json);if(!(await dialog.value.open({title:'恢复备份',message:'恢复会替换现有的笔记、待办、导图、账目、学习空间和个性化设置。请先导出当前备份。确定继续？'})))return;await api.post('/api/personal/backup',value);const saved=await loadAppearance(true);original.value=copy(saved);draft.value=copy(saved);message.value='备份已恢复，可到各页面查看。'}
async function chooseImport(){if(!isNative){input.value.click();return}await run(async()=>{const result=await nativeStore.importBackup();if(!result.cancelled)await restore(result.json)})}
async function importFile(event){const file=event.target.files?.[0];if(file)await run(async()=>{if(file.size>64*1024*1024)throw new Error('备份文件不能超过64MB');await restore(await file.text())});event.target.value=''}
async function refreshAi(){if(isNative){const value=await nativeStore.aiSettings();model.value=value.model;hasKey.value=value.hasKey}}
async function saveAi(clear=false){await run(async()=>{await nativeStore.saveAiSettings({key:key.value,model:model.value,clear});key.value='';await refreshAi();message.value=clear?'已切换为本地 AI。':'AI 配置已保存。'})}
onMounted(()=>run(async()=>{const saved=await loadAppearance();original.value=copy(saved);draft.value=copy(saved);loaded.value=true;await refreshAi()}))
onBeforeUnmount(()=>{if(dirty.value)applyAppearance(appearance.value)})
</script>
<template>
  <div class="zh-module p-4 personal-settings">
    <PageHeading title="个人设置" :caption="isPersonal?'让这片空间，更像你。':'个性化设置保存在当前账号。'" icon="settings" tone="lilac" />
    <div class="settings-panel">
      <div v-if="error" class="alert alert-danger" role="alert">{{ error }}</div><div v-if="message" class="alert alert-success" role="status">{{ message }}</div>
      <div class="settings-tabs" role="tablist" aria-label="设置分类" @keydown="navigateTabs">
        <button v-for="item in tabs" :key="item.id" type="button" role="tab" :id="'settings-tab-'+item.id"
          :aria-selected="tab===item.id" :tabindex="tab===item.id ? 0 : -1"
          :aria-controls="tab===item.id ? 'settings-'+item.id+'-panel' : undefined" @click="tab=item.id">
          {{ item.label }}
        </button>
      </div>
      <section v-if="tab==='personal'" class="zh-card p-3" role="tabpanel" id="settings-personal-panel" aria-labelledby="settings-tab-personal">
        <SettingsGroup id="settings-profile" title="昵称与头像" :caption="`${draft.displayName || auth.user?.username || '个人空间'} · ${draft.avatar.image?'照片头像':avatars[draft.avatar.preset]}`" :expanded="openGroup==='profile'" @toggle="toggleGroup('profile')">
        <template #leading><ProfileAvatar :value="draft.avatar" /></template>
        <label for="personal-name" class="form-label">个人昵称</label><input id="personal-name" v-model="draft.displayName" class="form-control" maxlength="24" :placeholder="auth.user?.username || '你的昵称'" />
        <h2 class="settings-section-label">设计头像</h2>
        <div class="settings-choice-grid"><button v-for="(label,value) in avatars" :key="value" class="settings-choice" :aria-pressed="draft.avatar.preset===value&&!draft.avatar.image" :aria-label="`头像：${label}`" @click="chooseAvatar(value)"><ProfileAvatar :value="{...draft.avatar,preset:value,image:''}" /><span>{{ label }}</span></button></div>
        <div class="settings-color-row"><label>头像颜色<input v-model="draft.avatar.color" type="color" aria-label="头像颜色" /></label><label>底色<input v-model="draft.avatar.background" type="color" aria-label="头像底色" /></label><button class="btn btn-sm btn-outline-secondary" :disabled="busy" @click="avatarInput.click()">上传头像</button></div>
        <input ref="avatarInput" type="file" accept="image/png,image/jpeg,image/webp" hidden aria-label="头像文件" @change="photo($event,true)" />
        <p class="settings-help">可自选颜色或使用照片。照片会自动裁成居中的方形头像。</p>
        </SettingsGroup>
        <SettingsGroup id="settings-theme" title="显示模式" :caption="themeLabels[draft.theme]" :expanded="openGroup==='theme'" @toggle="toggleGroup('theme')">
        <template #leading><span class="settings-leading" aria-hidden="true"><span class="settings-theme-dot" :class="draft.theme"></span></span></template>
        <div class="settings-choice-grid"><button v-for="(label,value) in themeLabels" :key="value" class="settings-choice" :aria-pressed="draft.theme===value" :aria-label="`显示模式：${label}`" @click="chooseTheme(value)"><span class="settings-theme-dot" :class="value" aria-hidden="true"></span>{{ label }}</button></div>
        <p class="settings-help">护眼模式使用暖色背景；跟随系统会自动切换浅色和黑夜。</p>
        </SettingsGroup>
        <SettingsGroup id="settings-background" title="背景" :caption="draft.background.image?'自定义图片':backgroundLabels[draft.background.preset]" :expanded="openGroup==='background'" @toggle="toggleGroup('background')">
        <template #leading><span class="settings-leading" aria-hidden="true"><span class="settings-bg-swatch" :class="draft.background.preset" :style="draft.background.image ? {backgroundImage:'var(--zh-wallpaper)'} : null"></span></span></template>
        <div class="settings-choice-grid"><button v-for="(label,value) in backgroundLabels" :key="value" class="settings-choice" :aria-pressed="draft.background.preset===value&&!draft.background.image" :aria-label="`背景：${label}`" @click="draft.background.preset=value;draft.background.image='';preview()"><span class="settings-bg-swatch" :class="value" aria-hidden="true"></span>{{ label }}</button></div>
        <div class="d-flex gap-2 flex-wrap mt-3"><button class="btn btn-sm btn-outline-secondary" :disabled="busy" @click="backgroundInput.click()">选择背景图</button><button v-if="draft.background.image" class="btn btn-sm btn-outline-secondary" @click="draft.background.image='';preview()">移除背景图</button></div>
        <input ref="backgroundInput" type="file" accept="image/png,image/jpeg,image/webp" hidden aria-label="背景图片文件" @change="photo($event,false)" />
        <label v-if="draft.background.image" class="settings-help d-block">背景可见度 {{ Math.round(draft.background.opacity*100) }}%<input v-model.number="draft.background.opacity" type="range" min="0" max="0.45" step="0.03" class="settings-range" aria-label="背景可见度" @input="preview" /></label>
        <p class="settings-help">图片会缩小后保存，正文面板保持清晰。</p>
        </SettingsGroup>
        <SettingsGroup id="settings-layout" title="布局与效果" :caption="`${draft.compact?'紧凑':'舒适'} · ${{auto:'自动效果',glass:'标准毛玻璃',lite:'轻量效果'}[draft.effects]}`" :expanded="openGroup==='layout'" @toggle="toggleGroup('layout')">
        <template #leading><span class="settings-leading" aria-hidden="true"><AppIcon name="dashboard" /></span></template>
        <label class="settings-toggle"><span>紧凑布局<small>缩小留白，优先展示内容</small></span><input v-model="draft.compact" type="checkbox" aria-label="紧凑布局" @change="preview" /></label>
        <label for="personal-effects" class="form-label mt-3">毛玻璃效果</label><select id="personal-effects" v-model="draft.effects" class="form-select" @change="preview"><option value="auto">自动：手机优先轻量效果</option><option value="glass">标准毛玻璃</option><option value="lite">轻量：减少模糊与阴影</option></select>
        </SettingsGroup>
        <div class="settings-save-bar">
          <button class="btn btn-outline-secondary" :disabled="busy||!dirty" @click="discard">放弃个性化修改</button>
          <button class="btn btn-primary" :disabled="busy||!loaded" @click="saveSettings">{{ busy?'保存中…':'保存个性化' }}</button>
        </div>
      </section>
      <section v-else-if="tab==='data'" class="zh-card p-3" role="tabpanel" id="settings-data-panel" aria-labelledby="settings-tab-data"><h2 class="h6">备份与恢复</h2><p class="settings-help">包含笔记、待办、导图、账目、草稿、学习空间和个性化设置。换机或卸载前，请把备份保存到能找回的位置。</p><div class="settings-backup-buttons"><button class="btn btn-primary" :disabled="busy" @click="backup">导出备份</button><button class="btn btn-outline-secondary" :disabled="busy" @click="chooseImport">导入备份</button></div><input ref="input" type="file" accept=".json,application/json" hidden @change="importFile" /><p class="settings-help mt-3">AI 密钥不在备份中，换机后需重新配置。</p></section>
      <section v-else class="zh-card p-3" role="tabpanel" id="settings-ai-panel" aria-labelledby="settings-tab-ai"><h2 class="h6">AI 助手</h2><p class="settings-help">默认使用本地摘要与标签。在线调用失败后自动降级，结果先预览再采用。</p><template v-if="isNative"><p class="small" :class="hasKey?'text-success':'text-muted'">{{ hasKey?'已配置在线 AI，密钥由手机加密保存。':'当前使用本地 AI，无需联网。' }}</p><label class="form-label" for="ai-key">DeepSeek API Key</label><input id="ai-key" v-model="key" type="password" class="form-control mb-3" autocomplete="off" maxlength="256" :placeholder="hasKey?'留空保留原密钥':'可选填写'" /><label class="form-label" for="ai-model">模型名称</label><input id="ai-model" v-model="model" class="form-control mb-3" maxlength="80" /><div class="d-flex flex-wrap gap-2"><button class="btn btn-primary" :disabled="busy" @click="saveAi(false)">保存 AI 配置</button><button v-if="hasKey" class="btn btn-outline-secondary" :disabled="busy" @click="saveAi(true)">切换为本地 AI</button></div></template><p v-else class="settings-help mb-0">{{ isPersonal?'浏览器个人版预览使用本地 AI。在线配置请在安卓应用中完成。':'网页版在线 AI 由服务端管理。' }}</p></section>
      <p class="settings-mini-caption">智汇笔记 1.6.1 · {{ isPersonal?'本地个人空间':'Web个人空间' }}</p>
    </div>
    <AppDialog ref="dialog" />
  </div>
</template>
