import {watch} from 'vue'
import {useRoute,useRouter} from 'vue-router'

export function useComposeCommand(name,open,ready=() => true) {
  const route=useRoute(), router=useRouter()
  watch(() => ready() && route.name===name && route.query.compose==='1',async requested => {
    if(!requested) return
    await router.replace({query:{...route.query,compose:undefined}})
    if(route.name===name) await open()
  },{immediate:true,flush:'post'})
}
