// Personal edition business rules. All persistence is injected and atomic;
// neither this module nor the local adapter sends requests to the Flask API.
import { createStudyState,validateStudyState } from '../study/service.js'
import { defaultPreferences,validatePreferences } from './preferences.js'
import { backlinks,noteGraph } from './note-graph.js'
import { snapshot,rememberRevision,revisionSummary,fitHistory } from './note-revisions.js'
import { BATCH_LIMIT,cardText,initialSchedule,reviewFields,storedCard } from './flashcards.js'
import { searchWorkspace,summarizeWorkspace } from './dashboard.js'
const optionalCollections=['learning','preferences','note_revisions','templates','flashcards']
const collections=['notes','notebooks','tags','todos','mindmaps','bills','drafts',...optionalCollections]
const clone=value => typeof structuredClone==='function' ? structuredClone(value) : JSON.parse(JSON.stringify(value))
const fail=message => {throw new Error(message)}
const own=(obj,key) => Object.prototype.hasOwnProperty.call(obj,key)
export function text(value,label,max=200,required=true) {
  if(typeof value !== 'string' || value.length>max || (required && !value.trim())) fail(label+'格式无效')
  return value.trim()
}
export function date(value,nullable=false) {
  if(nullable && (value === null || value === '')) return null
  if(typeof value !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(value) || value<'1900-01-01' || value>'9999-12-31') fail('日期格式必须为 YYYY-MM-DD')
  const parsed=new Date(value+'T00:00:00Z')
  if(Number.isNaN(parsed.getTime()) || parsed.toISOString().slice(0,10)!==value) fail('日期无效')
  return value
}
export function cents(value) {
  if(!['string','number'].includes(typeof value) || !/^\d+(\.\d{1,2})?$/.test(String(value))) fail('金额必须为正数且最多两位小数')
  const [whole,fraction='']=String(value).split('.')
  const result=Number(whole)*100+Number(fraction.padEnd(2,'0'))
  if(!Number.isSafeInteger(result) || result<=0 || result>9999999999) fail('金额必须大于零且不超过 99999999.99')
  return result
}
export function validateMap(value) {
  if(!value || value.format!=='node_tree') fail('导图必须是 node_tree 格式')
  const ids=new Set()
  function visit(node,depth=0) {
    if(!node || typeof node!=='object' || Array.isArray(node) || depth>64 || ids.size>=1000) fail('导图结构无效')
    const id=text(node.id,'节点 ID',100)
    if(ids.has(id)) fail('节点 ID 不能重复')
    ids.add(id)
    if(node.children!==undefined && !Array.isArray(node.children)) fail('children 必须为数组')
    const result={id,topic:text(node.topic,'节点文字'),children:(node.children || []).map(child => visit(child,depth+1))}
    if(node.direction!==undefined) {
      if(!['left','right'].includes(node.direction)) fail('节点方向无效')
      result.direction=node.direction
    }
    return result
  }
  const root=visit(value.data)
  return {meta:{name:root.topic,version:'1'},format:'node_tree',data:root}
}
export function toMap(note,content) {
  const root={id:'root',topic:note.title,children:[]}, stack=[{level:0,node:root}]
  content.headings(note.content_html).forEach(({level,title},index) => {
    while(stack[stack.length-1].level>=level) stack.pop()
    const node={id:'n'+(index+1),topic:title.slice(0,200),children:[]}
    stack[stack.length-1].node.children.push(node);stack.push({level,node})
  })
  return validateMap({format:'node_tree',data:root})
}
function initialState(now) {
  return {version:1,profile:{id:1,username:'个人空间',created_at:now()},seq:Object.fromEntries(collections.map(k => [k,0])),...Object.fromEntries(collections.map(k => [k,[]]))}
}
function id(value,nullable=false) {
  if(nullable && value===null) return null
  const parsed=typeof value==='string' && /^\d+$/.test(value) ? Number(value) : value
  if(!Number.isSafeInteger(parsed) || parsed<=0 || parsed>2147483646) fail('资源 ID 无效')
  return parsed
}
function resource(state,kind,value) {
  const item=state[kind].find(row => row.id===id(value))
  if(!item) fail('资源不存在')
  return item
}
function link(state,value,current=null) {
  if(value===null) return null
  const note=resource(state,'notes',value)
  if(note.is_deleted && note.id!==current) fail('不能关联回收站中的笔记')
  return note.id
}
function bool(value,label) {if(typeof value!=='boolean') fail(label+'必须为布尔值');return value}
function source(state,item) {
  const note=state.notes.find(n => n.id===item.note_id)
  return {...item,source_note:note ? {id:note.id,title:note.title,is_deleted:note.is_deleted} : null}
}
function cleanedTags(value) {
  if(!Array.isArray(value) || value.length>30) fail('标签必须是数组，最多30个')
  return [...new Set(value.map(name => text(name,'标签',50)))]
}
function noteTags(state,value,next) {
  const names=cleanedTags(value)
  for(const name of names) if(!state.tags.some(t => t.name===name)) next('tags',{name,user_id:1})
  return names
}
function applyNote(state,item,data,next,content,now,creating=false) {
  if(creating || own(data,'title')) item.title=text(data.title,'标题')
  if(creating || own(data,'content_html') || own(data,'content_md')) {
    const html=own(data,'content_html') ? data.content_html : null
    const md=own(data,'content_md') ? data.content_md : ''
    if((html!==null && (typeof html!=='string' || html.length>8*1024*1024)) || typeof md!=='string') fail('笔记正文格式无效或过大')
    Object.assign(item,content.normalize(html,md))
  }
  if(own(data,'notebook_id')) item.notebook_id=data.notebook_id===null ? null : resource(state,'notebooks',data.notebook_id).id
  if(own(data,'tags')) item.tags=noteTags(state,data.tags,next)
  if(own(data,'is_top')) item.is_top=bool(data.is_top,'置顶状态')
  item.updated_at=now()
}
function templateContent(data,content) {
  const name=text(data.name,'模板名称',100), category=text(data.category===undefined ? '' : data.category,'分类',50,false)
  if(typeof data.content_html!=='string' || new TextEncoder().encode(data.content_html).length>8*1024*1024) fail('模板正文须为 HTML 字符串且不超过 8MB')
  return {name,category,...content.normalize(data.content_html,''),tags:cleanedTags(data.tags===undefined ? [] : data.tags)}
}
function activeNote(state,value) {
  const note=resource(state,'notes',value)
  if(note.is_deleted) fail('笔记在回收站中')
  return note
}
function applyTodo(state,item,data,creating=false) {
  if(creating || own(data,'title')) item.title=text(data.title,'待办标题')
  if(own(data,'done')) item.done=bool(data.done,'完成状态')
  if(own(data,'due_date')) item.due_date=date(data.due_date,true)
  if(own(data,'note_id')) item.note_id=link(state,data.note_id,item.note_id)
}
function validateDraft(state,value,content) {
  if(!value || typeof value!=='object' || Array.isArray(value)) fail('草稿格式无效')
  const title=text(value.title || '','草稿标题',200,false), html=value.content_html || ''
  if(typeof html!=='string' || html.length>8*1024*1024) fail('草稿正文过大')
  const tags=value.tags || []
  if(!Array.isArray(tags) || tags.length>100 || tags.some(tag => typeof tag!=='string' || tag.length>1000)) fail('草稿标签格式无效')
  return {title,...content.normalize(html,value.content_md || ''),tags,notebook_id:state.notebooks.some(nb => nb.id===value.notebook_id) ? value.notebook_id : null}
}
function applyBill(item,data,creating=false) {
  if(creating || own(data,'type')) {if(!['收','支'].includes(data.type)) fail('收支类型无效');item.type=data.type}
  if(creating || own(data,'amount')) {item.amount_cents=cents(data.amount);item.amount=item.amount_cents/100}
  if(creating || own(data,'bill_date')) item.bill_date=date(data.bill_date)
  if(creating || own(data,'category')) item.category=text(data.category || '其他','分类',50)
  if(creating || own(data,'remark')) item.remark=text(data.remark || '','备注',200,false)
}
function monthly(state,month) {
  if(typeof month!=='string' || !/^\d{4}-\d{2}$/.test(month)) fail('月份格式必须为 YYYY-MM')
  date(month+'-01')
  const days=new Date(Date.UTC(Number(month.slice(0,4)),Number(month.slice(5)),0)).getUTCDate()
  const daily=Array.from({length:days},(_,i) => ({date:month+'-'+String(i+1).padStart(2,'0'),income:0,expense:0}))
  let income=0,expense=0
  const categories=new Map()
  for(const bill of state.bills.filter(b => b.bill_date.startsWith(month))) {
    const value=bill.amount_cents, day=daily[Number(bill.bill_date.slice(8))-1]
    if(bill.type==='收') {income+=value;day.income+=value}
    else {expense+=value;day.expense+=value;categories.set(bill.category,(categories.get(bill.category)||0)+value)}
  }
  return {month,income:income/100,expense:expense/100,balance:(income-expense)/100,daily:daily.map(d => ({...d,income:d.income/100,expense:d.expense/100})),categories:[...categories].map(([name,value]) => ({name,value:value/100}))}
}
export function validateBackup(value,content,now=() => new Date().toISOString()) {
  if(!value || value.format!=='zhihui-personal-backup' || value.version!==1 || !value.data || value.data.version!==1) fail('不是兼容的智汇笔记备份')
  const state=initialState(now), data=value.data
  for(const kind of collections) {
    const rows=optionalCollections.includes(kind) && data[kind]===undefined ? [] : data[kind]
    if(!Array.isArray(rows) || rows.length>10000) fail('备份中的数据列表无效')
    const seen=new Set()
    for(const row of rows) {
      const key=id(row?.id)
      if(seen.has(key)) fail('备份中的资源 ID 重复')
      seen.add(key)
      state[kind].push({...clone(row),id:key,user_id:1})
      state.seq[kind]=Math.max(state.seq[kind],key)
    }
  }
  const next=(kind,item) => {const row={...item,id:id(state.seq[kind]+1)};state.seq[kind]=row.id;state[kind].push(row);return row}
  const tagNames=new Set()
  for(const nb of state.notebooks) {nb.name=text(nb.name,'笔记本名称',100);nb.sort=Number.isSafeInteger(nb.sort) ? nb.sort : 0}
  for(const tag of state.tags) {tag.name=text(tag.name,'标签',50);if(tagNames.has(tag.name)) fail('备份标签重复');tagNames.add(tag.name)}
  for(const note of state.notes) {
    const previousUpdated=note.updated_at
    note.is_deleted=bool(note.is_deleted,'回收站状态');note.is_top=bool(note.is_top,'置顶状态')
    applyNote(state,note,note,next,content,now,true)
    if(typeof previousUpdated==='string' && !Number.isNaN(Date.parse(previousUpdated))) note.updated_at=previousUpdated
    note.created_at=typeof note.created_at==='string' ? note.created_at : now()
  }
  for(const revision of state.note_revisions) {
    revision.note_id=resource(state,'notes',revision.note_id).id
    revision.title=text(revision.title,'历史标题')
    revision.tags=cleanedTags(revision.tags).sort()
    if(typeof revision.created_at!=='string' || Number.isNaN(Date.parse(revision.created_at))) fail('版本时间无效')
    if(typeof revision.content_html!=='string' || revision.content_html.length>8*1024*1024 || typeof revision.content_md!=='string') fail('历史正文格式无效或过大')
    Object.assign(revision,content.normalize(revision.content_html,revision.content_md))
  }
  for(const template of state.templates) {
    if(typeof template.created_at!=='string' || Number.isNaN(Date.parse(template.created_at))) fail('模板时间无效')
    Object.assign(template,templateContent(template,content))
  }
  state.flashcards=state.flashcards.map(row => storedCard(row,row.note_id===null ? null : resource(state,'notes',row.note_id).id))
  for(const todo of state.todos) {applyTodo(state,todo,todo,true);todo.done=bool(todo.done,'完成状态')}
  for(const map of state.mindmaps) {
    map.title=text(map.title,'导图标题');map.map_json=validateMap(map.map_json)
    if(map.note_id!==null) resource(state,'notes',map.note_id)
  }
  for(const bill of state.bills) applyBill(bill,bill,true)
  // Drafts are temporary editing state and never interpreted as HTML on import.
  for(const draft of state.drafts) {
    draft.draft=validateDraft(state,draft.draft,content)
    if(draft.note_id!==null) resource(state,'notes',draft.note_id)
  }
  if(state.learning.length>1 || (state.learning[0] && state.learning[0].id!==1)) fail('学习空间记录无效')
  for(const row of state.learning) row.study=validateStudyState(row.study)
  if(state.preferences.length>1 || (state.preferences[0] && state.preferences[0].id!==1)) fail('个性化记录无效')
  for(const row of state.preferences) row.settings=validatePreferences(row.settings)
  for(const kind of collections) if(Number.isSafeInteger(data.seq?.[kind]) && data.seq[kind]>=state.seq[kind] && data.seq[kind]<=2147483646) state.seq[kind]=data.seq[kind]
  fitHistory(state)
  return state
}
export function notePreview(content_md,limit=100) {
  const text=content_md
    .replace(/!\[[^\]\n]*\]\((?:[^()\n]|\([^()\n]*\))*\)/g,' ')
    .replace(/<[!/?a-zA-Z][^<>]*>|\[([^\]\n]+)\]\(https?:\/\/[^)\n]*\)/gi,' $1 ')
    .replace(/(?:https?:\/\/|www\.|data:)[^\s<>]+/gi,' ')
    .replace(/\[\[([^\]\n]+)\]\]/g,'$1')
    .replace(/^[ \t]*(?:(?:#{1,6}|>|[-+*]|[0-9]+\.)[ \t]+)+/gm,'')
    .replace(/(\*\*|__|\*|_|\x60)([^\n*_\x60]+)\1/g,'$2')
    .replace(/\s+/g,' ').trim()
  return [...text].slice(0,limit).join('')
}

export function createPersonalService(store,content,ai,{now=() => new Date().toISOString()}={}) {
  let state, initError=null, tail=Promise.resolve()
  const ready=Promise.resolve().then(async () => {
    const saved=await store.load()
    if(saved) state=validateBackup({format:'zhihui-personal-backup',version:1,data:saved},content,now)
    else {state=initialState(now);await store.save(state)}
  }).catch(error => {initError=error})
  async function route(work,path,method,body) {
    const url=new URL(path,'https://localhost'), parts=url.pathname.split('/').filter(Boolean).slice(1), [kind,key,action]=parts, params=url.searchParams
    const next=(name,item) => {const row={...item,id:id(work.seq[name]+1)};work.seq[name]=row.id;work[name].push(row);return row}
    const data=body===undefined ? {} : body
    if(!data || typeof data!=='object' || Array.isArray(data)) fail('请求必须为 JSON 对象')
    if(kind==='auth') return work.profile
    if(method==='GET' && !key && kind==='search') return searchWorkspace(work,params.get('q') ?? '')
    if(method==='GET' && !key && kind==='dashboard') return summarizeWorkspace(work,now())
    if(kind==='preferences' && !key) {
      if(method==='GET') return work.preferences[0]?.settings || defaultPreferences()
      if(method==='PUT') {const settings=validatePreferences(data);work.preferences=[{id:1,user_id:1,settings}];work.seq.preferences=1;return settings}
      fail('操作无效')
    }
    if(kind==='study' && !key) {
      if(method==='GET') return work.learning[0]?.study || createStudyState()
      if(method==='PUT') {
        const study=validateStudyState(data)
        work.learning=[{id:1,user_id:1,study}];work.seq.learning=1
        return study
      }
      fail('操作无效')
    }
    if(kind==='personal' && key==='backup') {
      if(method==='GET') return {format:'zhihui-personal-backup',version:1,exported_at:now(),data:work}
      if(method==='POST') {Object.assign(work,validateBackup(data,content,now));return {message:'备份已恢复'}}
    }
    if(kind==='personal' && key==='draft') {
      if(method==='GET') return work.drafts[0] || null
      if(method==='DELETE') {work.drafts=[];return {}}
      if(method==='PUT') {
        work.drafts=[{id:1,note_id:data.note_id===null ? null : resource(work,'notes',data.note_id).id,draft:validateDraft(work,data.draft,content),updated_at:now()}]
        return {}
      }
    }
    if(kind==='notes' && method==='GET' && (key==='graph' || action==='backlinks')) {
      const notes=work.notes.filter(note => !note.is_deleted).sort((a,b) => a.id-b.id)
      if(key==='graph') return noteGraph(work,notes)
      return backlinks(notes,activeNote(work,key).id)
    }
    if(kind==='notes' && action==='revisions') {
      const note=activeNote(work,key), revisionId=parts[3]
      const revisions=work.note_revisions.filter(row => row.note_id===note.id).sort((a,b) => b.id-a.id)
      if(!revisionId && method==='GET' && parts.length===3) return revisions.map(revisionSummary)
      const revision=revisions.find(row => row.id===id(revisionId))
      if(!revision) fail('版本不存在')
      if(method==='GET' && parts.length===4) {
        const {content_html,content_md,tags}=revision
        return {...revisionSummary(revision),content_html,content_md,tags}
      }
      if(method==='DELETE' && parts.length===4) {
        work.note_revisions=work.note_revisions.filter(row => row.id!==revision.id)
        return {message:'已删除'}
      }
      if(method==='POST' && parts.length===5 && parts[4]==='restore') {
        const previous=snapshot(note)
        applyNote(work,note,revision,next,content,now)
        rememberRevision(work,note,previous,next,now)
        if(work.drafts[0]?.note_id===note.id) work.drafts=[]
        return note
      }
      fail('操作无效')
    }
    if(kind==='notes' && action==='tags' && method==='POST') {
      const note=activeNote(work,key), previous=snapshot(note)
      applyNote(work,note,{tags:own(data,'tags') ? data.tags : []},next,content,now)
      rememberRevision(work,note,previous,next,now)
      const {content_html,content_md,...summary}=note
      return summary
    }
    if(kind==='flashcards') {
      if(own(data,'note_id') && data.note_id!==null && !Number.isInteger(data.note_id)) fail('ID 必须是有效的正整数')
      if(method==='GET' && !key) {
        const noteId=params.has('note_id') ? id(params.get('note_id')) : null
        const dueOnly=params.has('due_only') ? params.get('due_only') : '0'
        if(!['0','1'].includes(dueOnly)) fail('到期筛选必须为 0 或 1')
        const due=now()
        return work.flashcards.filter(row => (noteId===null || row.note_id===noteId) && (dueOnly==='0' || row.due_at<=due))
          .sort((a,b) => a.due_at.localeCompare(b.due_at) || a.id-b.id).map(row => source(work,row))
      }
      if(method==='POST' && !key) {
        const batch=own(data,'items'), items=batch ? data.items : [data]
        if(!Array.isArray(items) || items.length<1 || items.length>BATCH_LIMIT) fail('每次保存 1 至 '+BATCH_LIMIT+' 张闪卡')
        const noteId=own(data,'note_id') ? link(work,data.note_id) : null
        const timestamp=now()
        const rows=items.map(cardText).map(fields => source(work,next('flashcards',{
          ...fields,user_id:1,note_id:noteId,...initialSchedule(timestamp),created_at:timestamp,updated_at:timestamp,
        })))
        return batch ? rows : rows[0]
      }
      const card=resource(work,'flashcards',key)
      if(method==='POST' && action==='review' && parts.length===3) {
        Object.assign(card,reviewFields(card,data,now()))
        return source(work,card)
      }
      if(method==='PUT' && !action) {
        const fields=cardText({...card,...data})
        if(own(data,'note_id')) card.note_id=link(work,data.note_id,card.note_id)
        Object.assign(card,fields,{updated_at:now()})
        return source(work,card)
      }
      if(method==='DELETE' && !action) {
        work.flashcards=work.flashcards.filter(row => row.id!==card.id)
        return {message:'闪卡已删除'}
      }
      fail('操作无效')
    }
    if(kind==='ai' && ['summary','tags','mindmap','flashcards'].includes(key) && method==='POST') {
      if(key==='flashcards' && !Number.isInteger(data.note_id)) fail('ID 必须是有效的正整数')
      const note=resource(work,'notes',data.note_id)
      if(note.is_deleted) fail('请先恢复笔记')
      if(!note.content_md.trim()) fail('正文为空，请先填写笔记内容')
      let body=note.content_md
      if(key==='mindmap') body=`笔记标题：${note.title}\n\n${body}`
      if(key==='flashcards') body='# '+note.title.replace(/\s+/g,' ')+'\n\n'+content.flashcardText(note.content_html)
      const result=await ai(key,body.slice(0,10000),body.length>10000)
      if(key==='mindmap' && result.map_json?.data) {
        result.map_json.data.topic=note.title.slice(0,200)
        result.map_json.meta.name=note.title.slice(0,200)
      }
      return result
    }
    if(kind==='notes' && action==='to-mindmap' && method==='POST') {
      const note=resource(work,'notes',key)
      if(note.is_deleted) fail('请先恢复笔记')
      const map={title:note.title,note_id:note.id,map_json:toMap(note,content),updated_at:now(),user_id:1}
      return params.get('preview')==='1' ? map : source(work,next('mindmaps',map))
    }
    if(!collections.includes(kind) || ['drafts','learning','preferences','note_revisions'].includes(kind)) fail('功能不存在')
    if(kind==='bills' && key==='monthly' && method==='GET') return monthly(work,params.get('month'))
    const noteSearch=kind==='notes' && key==='search'
    if(method==='GET' && (!key || noteSearch)) {
      let rows=work[kind]
      if(noteSearch && !params.get('q')?.trim()) fail('缺少搜索关键词 q')
      if(kind==='notes') {
        rows=rows.filter(n => n.is_deleted===(params.get('trash')==='1'))
        if(params.has('notebook_id')) {const value=params.get('notebook_id');const nb=value==='0' ? null : id(value);rows=rows.filter(n => n.notebook_id===nb)}
        if(params.has('tag')) rows=rows.filter(n => n.tags.includes(params.get('tag')))
        if(params.get('q')) {const q=params.get('q').toLowerCase();rows=rows.filter(n => (n.title+'\n'+n.content_md).toLowerCase().includes(q))}
        return [...rows].sort((a,b) => Number(b.is_top)-Number(a.is_top) || b.updated_at.localeCompare(a.updated_at) || b.id-a.id).map(({content_html,content_md,...row}) => {
          if(params.get('include_preview')==='1') {
            const preview=notePreview(content_md)
            if(preview) row.preview=preview
          }
          return row
        })
      }
      if(params.has('note_id')) rows=rows.filter(row => row.note_id===id(params.get('note_id')))
      if(kind==='todos' && params.has('done')) {if(!['0','1'].includes(params.get('done'))) fail('完成状态筛选无效');rows=rows.filter(t => t.done===(params.get('done')==='1'))}
      if(kind==='bills' && params.has('month')) {monthly(work,params.get('month'));rows=rows.filter(b => b.bill_date.startsWith(params.get('month')))}
      if(['todos','mindmaps'].includes(kind)) return [...rows].sort((a,b) => b.id-a.id).map(row => source(work,row))
      if(kind==='bills') return [...rows].sort((a,b) => b.bill_date.localeCompare(a.bill_date) || b.id-a.id)
      if(kind==='templates') return [...rows].sort((a,b) => b.id-a.id).map(({user_id,...template}) => template)
      return rows
    }
    if(method==='GET' && key) {const item=resource(work,kind,key);return ['todos','mindmaps'].includes(kind) ? source(work,item) : item}
    if(kind==='notes' && action==='restore' && method==='POST') {const item=resource(work,kind,key);item.is_deleted=false;item.updated_at=now();return item}
    if(method==='DELETE') {
      const item=resource(work,kind,key)
      if(kind==='notes') {item.is_deleted=true;item.updated_at=now()}
      else {
        work[kind]=work[kind].filter(row => row.id!==item.id)
        if(kind==='notebooks') for(const note of work.notes) if(note.notebook_id===item.id) note.notebook_id=null
        if(kind==='tags') for(const note of work.notes) note.tags=note.tags.filter(name => name!==item.name)
      }
      return {message:'已删除'}
    }
    if(!['POST','PUT'].includes(method)) fail('操作无效')
    const creating=method==='POST' && !key
    const item=creating ? {user_id:1,created_at:now()} : resource(work,kind,key)
    if(kind==='notes') {
      if(creating) Object.assign(item,{notebook_id:null,tags:[],is_top:false,is_deleted:false,content_html:'',content_md:''})
      else if(item.is_deleted) fail('笔记在回收站中')
      const previous=creating ? null : snapshot(item)
      applyNote(work,item,data,next,content,now,creating)
      if(previous) rememberRevision(work,item,previous,next,now)
    } else if(kind==='templates') {
      Object.assign(item,templateContent(data,content))
    } else if(kind==='notebooks' || kind==='tags') {
      const name=text(data.name,'名称',kind==='tags' ? 50 : 100)
      if(work[kind].some(row => row.id!==item.id && row.name===name)) fail('名称已存在')
      if(kind==='tags' && !creating) for(const note of work.notes) note.tags=note.tags.map(t => t===item.name ? name : t)
      item.name=name;item.sort=0
    } else if(kind==='todos') {
      if(creating) Object.assign(item,{note_id:null,done:false,due_date:null})
      applyTodo(work,item,data,creating)
    } else if(kind==='mindmaps') {
      if(creating) item.note_id=null
      if(creating || own(data,'title')) item.title=text(data.title,'导图标题')
      if(creating || own(data,'map_json')) item.map_json=validateMap(data.map_json)
      if(own(data,'note_id')) item.note_id=link(work,data.note_id,item.note_id)
      item.updated_at=now()
    } else if(kind==='bills') applyBill(item,data,creating)
    const row=creating ? next(kind,item) : item
    if(kind==='notes' && work.drafts[0] && work.drafts[0].note_id===(creating ? null : row.id)) work.drafts=[]
    if(kind==='templates') {
      const {user_id,...template}=row
      return template
    }
    return ['todos','mindmaps'].includes(kind) ? source(work,row) : row
  }
  return {
    ready,
    request(path,{method='GET',body}={}) {
      const task=tail.then(async () => {
        await ready
        if(initError) {
          if(path==='/api/auth/me') return initialState(now).profile
          if(path==='/api/personal/backup' && method==='POST') {
            const restored=validateBackup(body,content,now)
            await store.save(restored);state=restored;initError=null
            return {message:'备份已恢复'}
          }
          fail('本地数据读取失败，请到设置中恢复备份。现有数据已保留。')
        }
        const work=method==='GET' ? state : clone(state)
        const result=await route(work,path,method,body)
        if(method!=='GET' && !path.startsWith('/api/ai/') && !(path.includes('/to-mindmap') && path.includes('preview=1'))) {
          fitHistory(work)
          await store.save(work);state=work
        }
        return clone(result)
      })
      tail=task.catch(() => {})
      return task
    },
  }
}
