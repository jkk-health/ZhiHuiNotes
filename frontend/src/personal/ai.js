import { isNative,nativeStore } from './platform'
import { createAiEngine } from './ai-rules'
export { localResult,parseRemote } from './ai-rules'
export const generateAi=createAiEngine({
  settings:async () => isNative ? nativeStore.aiSettings() : {hasKey:false},
  remote:(kind,body) => nativeStore.ai({kind,text:body}),
})
