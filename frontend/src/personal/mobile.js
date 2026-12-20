import { App } from '@capacitor/app'
import { isNative } from './platform'
import { requestExit } from '../composables/useUnsaved'
export async function setupMobile(router) {
  if(!isNative) return
  await App.addListener('appStateChange',({isActive}) => {if(!isActive) window.dispatchEvent(new Event('zh-app-background'))})
  await App.addListener('backButton',async () => {
    const nativeDialog=Array.from(document.querySelectorAll('dialog[open]')).at(-1)
    if(nativeDialog) {nativeDialog.dispatchEvent(new Event('cancel',{cancelable:true}));return}
    const dialog=document.querySelector('.zh-dialog-mask')
    if(dialog) {dialog.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true}));return}
    const studyModal=document.querySelector('.study-modal')
    if(studyModal) {studyModal.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true}));return}
    if(document.querySelector('.mind-editor-expanded')) {window.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape'}));return}
    const overlay=Array.from(document.querySelectorAll('[data-overlay-layer]')).at(-1)
    if(overlay) {overlay.dispatchEvent(new Event('zh-close-layer'));return}
    if(document.querySelector('[data-personal-editor="true"]')) {window.dispatchEvent(new Event('zh-notes-back'));return}
    if(window.history.state?.back) router.back()
    else if(await requestExit()) await App.exitApp()
  })
}
