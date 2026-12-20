import { shallowRef,watch } from 'vue'
import { api } from '../api'
import { auth } from './auth'
import { isNative,isPersonal,nativeStore } from '../personal/platform'
import { defaultPreferences,validatePreferences } from '../personal/preferences'
export const appearance=shallowRef(defaultPreferences())
let pending,owner,wallpaper=''
// Media changes must follow the live preview, not overwrite it with the saved settings.
let applied = appearance.value
const dark=window.matchMedia('(prefers-color-scheme: dark)'),coarse=window.matchMedia('(pointer: coarse)')
const cacheKey=()=>isPersonal?'zh-appearance:personal':`zh-appearance:user:${auth.user?.id || 0}`
export function applyAppearance(value) {
  applied = value
  const root=document.documentElement
  const previous=root.dataset.theme
  root.dataset.theme=value.theme==='system'?(dark.matches?'dark':'light'):value.theme
  if(previous!==root.dataset.theme){window.dispatchEvent(new Event('zh-theme-change'));if(isNative)nativeStore.appearance({theme:root.dataset.theme}).catch(()=>{})}
  root.dataset.effects=value.effects==='auto'?(coarse.matches?'lite':'glass'):value.effects
  root.dataset.compact=String(value.compact)
  root.dataset.background=value.background.preset
  root.style.setProperty('--zh-wallpaper-opacity',String(value.background.opacity))
  if(wallpaper!==value.background.image){wallpaper=value.background.image;root.style.setProperty('--zh-wallpaper',wallpaper?`url("${wallpaper}")`:'none')}
}
export async function loadAppearance(force=false) {
  const id=auth.user?.id
  if(!id)return appearance.value
  if(!force&&owner===id&&pending)return pending
  owner=id
  pending=api.get('/api/preferences').then(value=>{
    if(auth.user?.id!==id)return appearance.value
    appearance.value=validatePreferences(value);applyAppearance(appearance.value)
    try {localStorage.setItem(cacheKey(),JSON.stringify({theme:value.theme,effects:value.effects,compact:value.compact}))} catch {}
    return appearance.value
  }).catch(error=>{pending=null;throw error})
  return pending
}
export async function saveAppearance(value) {
  const saved=validatePreferences(await api.put('/api/preferences',validatePreferences(value)))
  appearance.value=saved;applyAppearance(saved)
  try {localStorage.setItem(cacheKey(),JSON.stringify({theme:saved.theme,effects:saved.effects,compact:saved.compact}))} catch {}
  return saved
}
export function setupAppearance() {
  applyAppearance(defaultPreferences())
  if(isPersonal)try{const cached=JSON.parse(localStorage.getItem(cacheKey())||'null');if(cached)applyAppearance(validatePreferences({...defaultPreferences(),...cached}))}catch{}
  watch(()=>auth.user?.id,(id,old)=>{if(id&&id!==old){pending=null;loadAppearance().catch(()=>{})}else if(!id){owner=null;pending=null;appearance.value=defaultPreferences();applyAppearance(appearance.value)}})
  const change=()=>{if(applied.theme==='system'||applied.effects==='auto')applyAppearance(applied)}
  dark.addEventListener('change',change);coarse.addEventListener('change',change)
  if(import.meta.hot)import.meta.hot.dispose(()=>{dark.removeEventListener('change',change);coarse.removeEventListener('change',change)})
}
