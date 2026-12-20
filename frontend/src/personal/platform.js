import { Capacitor, registerPlugin } from '@capacitor/core'
export const isPersonal=Capacitor.isNativePlatform() || import.meta.env.MODE==='personal' || import.meta.env.VITE_PERSONAL_APP==='true'
export const isNative=Capacitor.isNativePlatform()
export const nativeStore=registerPlugin('PersonalStore')
