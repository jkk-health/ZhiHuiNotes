import { isNative,nativeStore } from './platform'
let database
function browserDb() {
  if(!database) database=new Promise((resolve,reject) => {
    const open=indexedDB.open('zhihui-personal-v1',1)
    open.onupgradeneeded=() => open.result.createObjectStore('data')
    open.onsuccess=() => resolve(open.result)
    open.onerror=() => reject(new Error('无法打开本地数据库'))
  })
  return database
}
export const repository={
  async load() {
    if(isNative) return (await nativeStore.load()).state || null
    const db=await browserDb()
    return new Promise((resolve,reject) => {
      const request=db.transaction('data','readonly').objectStore('data').get('state')
      request.onsuccess=() => resolve(request.result || null)
      request.onerror=() => reject(new Error('读取本地数据失败'))
    })
  },
  async save(state) {
    if(isNative) {await nativeStore.save({state});return}
    const db=await browserDb()
    await new Promise((resolve,reject) => {
      const tx=db.transaction('data','readwrite')
      tx.objectStore('data').put(state,'state')
      tx.oncomplete=() => resolve()
      tx.onerror=tx.onabort=() => reject(new Error('保存失败，请检查手机存储空间'))
    })
  },
}
