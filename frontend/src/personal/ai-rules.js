import { BACK_LIMIT,FRONT_LIMIT,cardText } from './flashcards.js'

const lexicon={'算法':['算法','动态规划','排序','二叉树'],'Python':['python','flask','pytest'],'前端':['vue','javascript','vite','前端'],'数据库':['sql','数据库','sqlite'],'操作系统':['操作系统','线程','进程','死锁'],'计算机网络':['tcp','网络','http'],'学习':['学习','复习','考试','课程'],'项目开发':['项目','开发','接口','git'],'生活':['生活','宿舍','食堂'],'理财':['记账','收入','支出','预算']}
const MAX_SUMMARY_CHARS=200
const PREVIEW_LIMIT=8
const count=(text,word) => text.split(word).length-1
function localMindmap(body) {
  const lines=body.split(/\n+/).map(line => line.trim()).filter(Boolean)
  const titleLine=lines.find(line => /^(笔记标题|标题|title)\s*[:：]/i.test(line))
  const root=(titleLine ? titleLine.replace(/^(笔记标题|标题|title)\s*[:：]/i,'').trim() : lines[0] || '思维导图').slice(0,200) || '思维导图'
  const children=[]
  const add=line => { const topic=line.replace(/^(?:#{1,6}|[-*+•]|\d+[.)])\s*/,'').trim(); if(topic && topic.toLocaleLowerCase()!==root.toLocaleLowerCase()) children.push({id:'n'+(children.length+1),topic:topic.slice(0,200),children:[]}) }
  for(const line of lines.slice(1)) { add(line); if(children.length>=24) break }
  if(!children.length) for(const sentence of body.split(/(?<=[。！？.!?])\s*|\n+/).map(value => value.trim()).filter(Boolean)) { add(sentence); if(children.length>=12) break }
  return {meta:{name:root,version:'1'},format:'node_tree',data:{id:'root',topic:root,children}}
}
function validateMindmap(value) {
  if(!value || value.format!=='node_tree' || !value.data || typeof value.data!=='object' || Array.isArray(value.data)) throw new Error('invalid_response')
  const ids=new Set(), visit=(node,depth=0) => {
    if(!node || typeof node!=='object' || Array.isArray(node) || depth>64 || ids.size>=1000) throw new Error('invalid_response')
    if(typeof node.id!=='string' || !node.id.trim() || node.id.length>100 || ids.has(node.id)) throw new Error('invalid_response')
    if(typeof node.topic!=='string' || !node.topic.trim() || node.topic.length>200) throw new Error('invalid_response')
    if(node.direction!==undefined && !['left','right'].includes(node.direction)) throw new Error('invalid_response')
    if(node.children!==undefined && !Array.isArray(node.children)) throw new Error('invalid_response')
    ids.add(node.id)
    return {id:node.id.trim(),topic:node.topic.trim(),...(node.direction ? {direction:node.direction} : {}),children:(node.children||[]).map(child => visit(child,depth+1))}
  }
  const root=visit(value.data)
  return {meta:{name:root.topic,version:'1'},format:'node_tree',data:root}
}
function localFlashcards(body) {
  const cards=new Map()
  let section='', lines=[]
  function add(front,back) {
    front=[...front.trim()].slice(0,FRONT_LIMIT).join('').trimEnd()
    back=[...back.trim()].slice(0,BACK_LIMIT).join('').trimEnd()
    if(front && back && cards.size<PREVIEW_LIMIT) cards.set(JSON.stringify([front,back]),{front,back})
  }
  for(const raw of body.split(/\r?\n/)) {
    const line=raw.trim().replace(/^(?:[-*+•]|\d+[.)])\s+/,'')
    const heading=line.match(/^#{1,6}\s+(.+)$/)
    const pair=line.match(/^([^:：]{1,120})[:：]\s*([^/\s].*)$/u)
    if(heading) {
      add(section,lines.join('\n'))
      section=heading[1];lines=[]
    } else if(pair) add(pair[1],pair[2])
    else if(line) lines.push(line)
  }
  add(section,lines.join('\n'))
  return [...cards.values()]
}
export function localResult(kind,body) {
  if(kind==='flashcards') return localFlashcards(body)
  const lower=body.toLowerCase()
  if(kind==='mindmap') return localMindmap(body)
  if(kind==='tags') {
    const result=Object.entries(lexicon).map(([label,words]) => ({label,score:words.reduce((total,word) => total+count(lower,word),0)})).filter(row => row.score).sort((a,b) => b.score-a.score || a.label.localeCompare(b.label)).map(row => row.label)
    const labelKeys=new Set(result.map(label => label.toLocaleLowerCase()))
    const frequencies=new Map()
    for(const word of body.match(/\b[A-Za-z][A-Za-z0-9+#.-]{2,}\b/g) || []) {
      if(!['the','and','for','with','from','this','that'].includes(word.toLowerCase())) frequencies.set(word,(frequencies.get(word)||0)+1)
    }
    for(const [word] of [...frequencies].sort((a,b) => b[1]-a[1])) { const candidate=word.slice(0,50); if(!labelKeys.has(candidate.toLocaleLowerCase())) { result.push(candidate);labelKeys.add(candidate.toLocaleLowerCase()) } }
    return result.slice(0,5)
  }
  const sentences=body.split(/(?<=[。！？.!?])\s*|\n+/).map(s => s.trim()).filter(Boolean)
  const words=Object.values(lexicon).flat()
  const ranked=sentences.map((value,index) => ({index,score:words.reduce((total,word) => total+count(value.toLowerCase(),word),0)})).sort((a,b) => b.score-a.score || a.index-b.index)
  const chosen=[...new Set([0,...ranked.slice(0,2).map(row => row.index)])].sort((a,b) => a-b).map(i => sentences[i]).join(' ')
  return chosen.slice(0,200)+(chosen.length>200 ? '…' : '')
}
export function parseRemote(kind,raw) {
  const parsed=JSON.parse(raw.replace(/^```(?:json)?\s*|\s*```$/g,'').trim())
  const value=kind==='mindmap' ? parsed.map_json : parsed[kind]
  if(kind==='mindmap') return validateMindmap(value)
  if(kind==='flashcards') {
    if(!Array.isArray(value) || !value.length || value.length>PREVIEW_LIMIT) throw new Error('invalid_response')
    return [...new Map(value.map(cardText).map(card => [JSON.stringify([card.front,card.back]),card])).values()]
  }
  if(kind==='summary') {
    if(typeof value!=='string' || !value.trim() || value.length>MAX_SUMMARY_CHARS) throw new Error('invalid_response')
    return value.trim()
  }
  if(!Array.isArray(value) || value.some(tag => typeof tag!=='string' || !tag.trim() || tag.length>50)) throw new Error('invalid_response')
  const tags=[...new Set(value.map(tag => tag.trim()))]
  if(tags.length>5) throw new Error('invalid_response')
  return tags
}
export function createAiEngine({settings,remote,timeout=8000}) {
  return async (kind,body,truncated=false) => {
    let reason='no_key',timer
    try {
      if((await settings()).hasKey) {
        const response=await Promise.race([remote(kind,body),new Promise((_,reject) => {timer=setTimeout(() => reject(new Error('timeout')),timeout)})])
        let result
        try {result=parseRemote(kind,response.content)} catch {throw new Error('invalid_response')}
        return { ...(kind==='mindmap' ? {map_json:result} : {[kind]:result}), engine:'api',input_truncated:truncated }
      }
    } catch(error) {reason=['timeout','invalid_response','auth_error'].includes(error.message) ? error.message : 'api_error'}
    finally {clearTimeout(timer)}
    return { ...(kind==='mindmap' ? {map_json:localResult(kind,body)} : {[kind]:localResult(kind,body)}), engine:'local',reason,input_truncated:truncated }
  }
}
