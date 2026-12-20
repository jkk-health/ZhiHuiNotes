import test from 'node:test'
import assert from 'node:assert/strict'
import {createPersonalService,notePreview,cents,date,validateMap} from '../src/personal/service.js'
import {createStudyState,classroomTemplate} from '../src/study/service.js'
import {rateFlashcard,ratings} from '../src/utils/flashcardSchedule.js'
import {localResult} from '../src/personal/ai-rules.js'
const clone=value => JSON.parse(JSON.stringify(value))
const content={normalize:(html,md='') => ({content_html:html===null ? '<p>'+md+'</p>' : html,content_md:(html===null ? md : html).replace(/<[^>]*>/g,' ').trim()}),headings:html => [...html.matchAll(/<h([123])[^>]*>(.*?)<\/h\1>/g)].map(m => ({level:Number(m[1]),title:m[2]})),
  flashcardText:html => html.replace(/<h([1-6])>/g,(_,level) => '#'.repeat(Number(level))+' ').replace(/<\/[^>]*>/g,'\n').replace(/<[^>]*>/g,''),
}
function fixture(saved=null,now=() => '2026-10-13T10:00:00.000Z') {
  const store={value:saved && clone(saved),fail:false,load:async () => store.value,save:async value => {if(store.fail) throw new Error('disk full');store.value=clone(value)}}
  const ai=async (kind,body,truncated) => kind==='mindmap'
    ? {map_json:{meta:{name:'课程复习',version:'1'},format:'node_tree',data:{id:'root',topic:'课程复习',children:[{id:'n1',topic:'AI生成',children:[]}]}},engine:'local',reason:'no_key',input_truncated:truncated}
    : ({[kind]:kind==='summary' ? body.slice(0,200) : kind==='flashcards' ? localResult(kind,body) : ['Python'],engine:'local',reason:'no_key',input_truncated:truncated})
  const service=createPersonalService(store,content,ai,{now})
  const api={get:path => service.request(path),post:(path,body) => service.request(path,{method:'POST',body}),put:(path,body) => service.request(path,{method:'PUT',body}),del:path => service.request(path,{method:'DELETE'})}
  return {store,service,api}
}
const note=api => api.post('/api/notes',{title:'复习计划',content_html:'<h1>Python</h1><h3>Flask</h3><h2>SQLite</h2>',tags:['学习']})

test('个人概览按北京时间归日，搜索只返回分组摘要并排除回收站',async () => {
  let now='2026-12-09T15:59:00.000Z'
  const {api}=fixture(null,() => now)
  const todo=await api.post('/api/todos',{title:'任务 Anchor%_',due_date:'2026-12-09'})
  now='2026-12-09T16:10:00.000Z'
  const item=await api.post('/api/notes',{title:'有效笔记',content_html:'<p>Anchor%_🙂</p>'})
  const discarded=await api.post('/api/notes',{title:'回收站 Anchor%_'})
  await api.del('/api/notes/'+discarded.id)
  const card=await api.post('/api/flashcards',{front:'提问',back:'Anchor%_'})
  await api.post('/api/flashcards/'+card.id+'/review',rateFlashcard(card,4,new Date(now)))
  await api.post('/api/bills',{type:'收',amount:12.34,bill_date:'2026-12-01'})
  await api.post('/api/bills',{type:'支',amount:2.30,bill_date:'2026-12-10'})
  await api.post('/api/bills',{type:'支',amount:100,bill_date:'2026-11-30'})
  assert.deepEqual(await api.get('/api/search?'+new URLSearchParams({q:'anchor%_'})),{
    notes:[{id:item.id,title:item.title}],todos:[{id:todo.id,title:todo.title}],
    mindmaps:[],flashcards:[{id:card.id,title:card.front}],
  })
  assert.deepEqual(await api.get('/api/search?q=+'),{notes:[],todos:[],mindmaps:[],flashcards:[]})
  const result=await api.get('/api/dashboard')
  assert.deepEqual(result.counts,{notes:1,characters:9,open_todos:1,overdue_todos:1,due_flashcards:0,mindmaps:0})
  assert.equal(result.heatmap.length,90)
  assert.deepEqual(result.heatmap[0],{date:'2026-09-12',count:0})
  assert.deepEqual(result.heatmap.slice(-2),[{date:'2026-12-09',count:1},{date:'2026-12-10',count:2}])
  assert.deepEqual(result.month_bill,{month:'2026-12',income:12.34,expense:2.3,balance:10.04})
  assert.deepEqual(result.recent_notes,[{id:item.id,title:item.title,updated_at:now}])
})

test('旧备份补空闪卡，离线生成只预览，选中项关联来源且回收站保留',async () => {
  const {api}=fixture()
  const n=await api.post('/api/notes',{title:'数据库',content_html:'<h4>索引</h4><p>加快查询。</p><p>事务：原子提交。</p>'})
  const old=await api.get('/api/personal/backup')
  delete old.data.flashcards;delete old.data.seq.flashcards
  const upgraded=fixture(old.data)
  await upgraded.api.post('/api/personal/backup',old)
  const preview=await upgraded.api.post('/api/ai/flashcards',{note_id:n.id})
  assert.equal(preview.engine,'local')
  assert.deepEqual(preview.flashcards,[{front:'事务',back:'原子提交。'},{front:'索引',back:'加快查询。'}])
  assert.deepEqual(await upgraded.api.get('/api/flashcards'),[])
  await assert.rejects(upgraded.api.post('/api/flashcards',{note_id:n.id,items:[preview.flashcards[0],{front:'坏卡'}]}),/答案/)
  assert.deepEqual(await upgraded.api.get('/api/flashcards'),[])
  const [card]=await upgraded.api.post('/api/flashcards',{note_id:n.id,items:[preview.flashcards[1]]})
  assert.equal(card.front,'索引')
  assert.equal(card.source_note.title,'数据库')
  await upgraded.api.del('/api/notes/'+n.id)
  const restored=fixture(upgraded.store.value)
  assert.deepEqual((await restored.api.get('/api/flashcards?note_id='+n.id)).map(row => row.source_note.is_deleted),[true])
  const updated=await restored.api.put('/api/flashcards/'+card.id,{back:'修改后仍可复习'})
  assert.equal(updated.back,'修改后仍可复习')
  assert.equal(updated.due_at,card.due_at)
  await restored.api.del('/api/flashcards/'+card.id)
  assert.deepEqual(await restored.api.get('/api/flashcards'),[])
})

test('FSRS 四档推进到期时间，校验错误和重复评分不覆盖已存进度',async () => {
  let now='2026-10-13T10:00:00.000Z'
  const {api,store}=fixture(null,() => now)
  const delays=[1,6,10,8*24*60]
  for(const [index,[rating]] of ratings.entries()) {
    const card=await api.post('/api/flashcards',{front:'问题 '+rating,back:'答案'})
    const path='/api/flashcards/'+card.id+'/review'
    const update=rateFlashcard(card,rating,new Date(now))
    await assert.rejects(api.post(path,{...update,difficulty:Infinity}),/difficulty/)
    const [first,duplicate]=await Promise.allSettled([api.post(path,update),api.post(path,update)])
    assert.equal(first.status,'fulfilled')
    assert.equal(duplicate.status,'rejected')
    assert.match(duplicate.reason.message,/进度已更新/)
    const saved=first.value
    assert.equal(Date.parse(saved.due_at)-Date.parse(now),delays[index]*60000)
    assert.equal(saved.reps,1)
    assert.equal(saved.last_rating,rating)
  }
  assert.deepEqual(await api.get('/api/flashcards?due_only=1'),[])
  await assert.rejects(api.get('/api/flashcards?due_only=2'),/到期筛选/)
  const backup=await api.get('/api/personal/backup')
  const reopened=fixture(store.value,() => now)
  assert.deepEqual(await reopened.api.get('/api/flashcards'),await api.get('/api/flashcards'))
  const restored=fixture(null,() => now)
  await restored.api.post('/api/personal/backup',backup)
  assert.deepEqual(await restored.api.get('/api/flashcards'),await api.get('/api/flashcards'))
  now='2026-10-13T10:10:00.000Z'
  const due=await reopened.api.get('/api/flashcards?due_only=1')
  assert.deepEqual(due.map(row => row.last_rating),[1,2,3])
  const learning=due[2]
  const reviewed=await reopened.api.post('/api/flashcards/'+learning.id+'/review',rateFlashcard(learning,3,new Date(now)))
  assert.equal(reviewed.state,2)
  assert.equal(reviewed.reps,2)
})

test('旧备份兼容版本、模板集合，恢复版本会保留当前稿并能重新打开',async () => {
  const {api,store}=fixture(), n=await note(api)
  const old=await api.get('/api/personal/backup')
  for(const kind of ['note_revisions','templates']) {
    delete old.data[kind]
    delete old.data.seq[kind]
  }
  const upgraded=fixture()
  await upgraded.api.post('/api/personal/backup',old)
  const path='/api/notes/'+n.id
  assert.deepEqual(await upgraded.api.get(path+'/revisions'),[])
  assert.deepEqual(await upgraded.api.get('/api/templates'),[])
  await upgraded.api.put(path,{is_top:true})
  assert.deepEqual(await upgraded.api.get(path+'/revisions'),[])
  await upgraded.api.put(path,{title:'新版',tags:['实验'],content_html:'<p>写测试</p>'})
  const entries=await upgraded.api.get(path+'/revisions')
  assert.equal(entries.length,1)
  assert.equal(entries[0].content_html,undefined)
  const restored=await upgraded.api.post(path+'/revisions/'+entries[0].id+'/restore',{})
  assert.equal(restored.title,n.title)
  assert.equal(restored.content_html,n.content_html)
  assert.equal(restored.is_top,true)
  const latest=await upgraded.api.get(path+'/revisions')
  assert.equal(latest[0].title,'新版')
  const disk=fixture(upgraded.store.value)
  assert.deepEqual(await disk.api.get(path+'/revisions'),latest)
  assert.equal((await api.get(path)).title,n.title)
  assert.equal(store.value.version,1)
})

test('个人笔记按篇限制历史数量且总体配额优先清除较旧的大版本',async () => {
  const {api,store}=fixture()
  const img='<img src="data:image/png;base64,'+'a'.repeat(1_200_000)+'">'
  const n=await api.post('/api/notes',{title:'大图',content_html:img})
  for(let i=0;i<8;i++) await api.put('/api/notes/'+n.id,{title:'大图'+i})
  assert.deepEqual((await api.get('/api/notes/'+n.id+'/revisions')).map(row => row.title),
    ['大图6','大图5','大图4','大图3','大图2'])
  for(let i=0;i<11;i++) {
    const item=await api.post('/api/notes',{title:'其他'+i,content_html:img})
    await api.put('/api/notes/'+item.id,{title:'下一版'+i})
  }
  assert.ok(new TextEncoder().encode(JSON.stringify(store.value.note_revisions)).byteLength<=16*1024*1024)
  assert.equal((await api.get('/api/notes')).length,12)
  assert.ok((await api.get('/api/notes/'+n.id+'/revisions')).length<5)
  assert.ok(store.value.note_revisions.some(row => row.title==='其他10'))
})

test('个人版图谱处理同名、改名和回收站，模板 CRUD 可随备份迁移',async () => {
  const {api}=fixture()
  const first=await api.post('/api/notes',{title:'讲义'})
  const second=await api.post('/api/notes',{title:'课堂',content_md:'看 [[讲义]]，以及 [[讲义]]。',tags:['课程']})
  const path='/api/notes/'+second.id+'/backlinks'
  assert.deepEqual((await api.get(path)).outgoing,[{id:first.id,title:'讲义'}])
  assert.equal((await api.get('/api/notes/'+first.id+'/backlinks')).incoming[0].id,second.id)
  assert.equal((await api.get('/api/notes/graph')).edges.filter(edge => edge.kind==='wikilink').length,1)
  const duplicate=await api.post('/api/notes',{title:'讲义'})
  assert.deepEqual((await api.get(path)).unresolved,[{title:'讲义',reason:'ambiguous'}])
  await api.del('/api/notes/'+duplicate.id)
  assert.equal((await api.get(path)).outgoing[0].id,first.id)
  await api.put('/api/notes/'+first.id,{title:'改名'})
  assert.deepEqual((await api.get(path)).unresolved,[{title:'讲义',reason:'missing'}])
  const template={name:'课堂模板',category:'学习',content_html:'<h2>主要概念</h2>',tags:['课程']}
  const item=await api.post('/api/templates',template)
  const revised=await api.put('/api/templates/'+item.id,{...template,name:'新模板'})
  assert.deepEqual(await api.get('/api/templates'),[revised])
  const imported=fixture()
  await imported.api.post('/api/personal/backup',await api.get('/api/personal/backup'))
  assert.deepEqual(await imported.api.get('/api/templates'),[revised])
  await imported.api.del('/api/templates/'+item.id)
  assert.deepEqual(await imported.api.get('/api/templates'),[])
})

test('旧版七类数据升级保留笔记并补空学习空间',async () => {
  const {api,store}=fixture();await note(api)
  const legacy=clone(store.value);delete legacy.learning;delete legacy.seq.learning
  const upgraded=fixture(legacy)
  assert.equal((await upgraded.api.get('/api/notes')).length,1)
  assert.deepEqual(await upgraded.api.get('/api/study'),createStudyState())
})

test('学习空间存储与整机备份恢复；非法修改不覆盖数据',async () => {
  const {api,store}=fixture(), dataset=classroomTemplate()
  const value={...createStudyState(),classrooms:dataset,favorites:[dataset.rooms[0].id]}
  await api.put('/api/study',value)
  assert.deepEqual(await fixture(store.value).api.get('/api/study'),value)
  await assert.rejects(api.put('/api/study',{...value,favorites:['not-a-room']}))
  assert.deepEqual(await api.get('/api/study'),value)
  const backup=await api.get('/api/personal/backup')
  const clean=fixture();await clean.api.post('/api/personal/backup',backup)
  assert.deepEqual(await clean.api.get('/api/study'),value)
})

test('学习空间写入失败保留当前内存和磁盘状态',async () => {
  const {api,store}=fixture();await api.get('/api/study')
  store.fail=true
  await assert.rejects(api.put('/api/study',{...createStudyState(),classrooms:classroomTemplate()}),/disk full/)
  assert.equal((await api.get('/api/study')).classrooms,null)
  assert.deepEqual(store.value.learning,[])
})

test('个人版直接打开，无账号、无远程服务依赖',async () => {
  const {api,store}=fixture();assert.equal((await api.get('/api/auth/me')).username,'个人空间')
  assert.deepEqual(await api.get('/api/notes'),[]);assert.equal(store.value.version,1)
})
test('笔记正文副本、标签、分组与全文搜索',async () => {
  const {api}=fixture(), nb=await api.post('/api/notebooks',{name:'课程'})
  const n=await api.post('/api/notes',{title:'接口',content_html:'<p>Python Flask 学习</p>',notebook_id:nb.id,tags:['学习','学习']})
  assert.equal(n.content_md,'Python Flask 学习');assert.deepEqual(n.tags,['学习'])
  assert.equal((await api.get('/api/notes?q=flask')).length,1)
  assert.equal((await api.get('/api/notes?tag=生活')).length,0)
  assert.equal((await api.get('/api/notes?notebook_id='+nb.id)).length,1)
  assert.equal('content_html' in (await api.get('/api/notes'))[0],false)
  await api.del('/api/notebooks/'+nb.id);assert.equal((await api.get('/api/notes/'+n.id)).notebook_id,null)
})
test('标签改名、去重与删除保持笔记关联一致',async () => {
  const {api}=fixture(), n=await note(api), t=(await api.get('/api/tags'))[0]
  await api.put('/api/tags/'+t.id,{name:'课程复习'})
  assert.deepEqual((await api.get('/api/notes/'+n.id)).tags,['课程复习'])
  await api.post('/api/tags',{name:'生活'})
  await assert.rejects(api.put('/api/tags/'+t.id,{name:'生活'}),/已存在/)
  await api.del('/api/tags/'+t.id);assert.deepEqual((await api.get('/api/notes/'+n.id)).tags,[])
})
test('旧纯文本正文仍能编辑和搜索',async () => {
  const {api}=fixture(), n=await api.post('/api/notes',{title:'旧笔记',content_md:'SQLite 课程'})
  assert.equal(n.content_md,'SQLite 课程')
  await api.put('/api/notes/'+n.id,{content_md:'新的 Python 正文'})
  assert.equal((await api.get('/api/notes?q=Python')).length,1)
})
test('待办完成、日期、解除关联与刷新恢复',async () => {
  const {api,store}=fixture(), n=await note(api), t=await api.post('/api/todos',{title:'学习',note_id:n.id,due_date:'2026-10-14'})
  assert.equal(t.source_note.title,n.title)
  await api.put('/api/todos/'+t.id,{done:true,note_id:null})
  const restarted=fixture(store.value);assert.equal((await restarted.api.get('/api/todos?done=1'))[0].source_note,null)
  assert.equal((await restarted.api.get('/api/todos?done=0')).length,0)
})
test('回收站来源保留，恢复后关联仍可跳转',async () => {
  const {api}=fixture(), n=await note(api), t=await api.post('/api/todos',{title:'学习',note_id:n.id}), m=await api.post('/api/notes/'+n.id+'/to-mindmap',{})
  await api.del('/api/notes/'+n.id)
  assert.equal((await api.get('/api/todos/'+t.id)).source_note.is_deleted,true)
  assert.equal((await api.get('/api/mindmaps/'+m.id)).source_note.is_deleted,true)
  await api.put('/api/todos/'+t.id,{title:'仍可编辑'})
  await assert.rejects(api.post('/api/todos',{title:'新关联',note_id:n.id}),/回收站/)
  await api.post('/api/notes/'+n.id+'/restore',{})
  assert.equal((await api.get('/api/todos/'+t.id)).source_note.is_deleted,false)
})
test('标题跳级按最近浅级节点转换；预览不写入数据库',async () => {
  const {api}=fixture(), n=await note(api)
  const preview=await api.post('/api/notes/'+n.id+'/to-mindmap?preview=1',{})
  assert.equal(preview.map_json.data.children[0].children.length,2)
  assert.equal((await api.get('/api/mindmaps')).length,0)
  const saved=await api.post('/api/notes/'+n.id+'/to-mindmap',{})
  assert.deepEqual((await api.get('/api/mindmaps/'+saved.id)).map_json,preview.map_json)
})
test('非法导图和重复节点ID被拒绝',() => {
  assert.throws(() => validateMap({format:'node_tree',data:{id:'r',topic:'根',children:[{id:'r',topic:'重复'}]}}),/重复/)
  assert.throws(() => validateMap({format:'node_tree',data:{id:'r',topic:'根',children:{}}}),/数组/)
  assert.throws(() => validateMap('{bad json}'),/格式/)
})
test('金额按整数分计算，拒绝精度、范围和类型错误',() => {
  assert.equal(cents('0.10')+cents('0.20'),30)
  for(const value of [0,-1,true,'1e2','0.001','NaN','Infinity','100000000.00',{},null]) assert.throws(() => cents(value))
  assert.equal(cents('99999999.99'),9999999999)
})
test('日期和月份校验，包括闰年',() => {
  assert.equal(date('2024-02-29'),'2024-02-29')
  for(const value of ['2026-02-29','2026-13-01','2026-01-32','x']) assert.throws(() => date(value))
})
test('记账跨月、修改、删除和空月份补零',async () => {
  const {api}=fixture()
  const b=await api.post('/api/bills',{type:'支',amount:'0.10',bill_date:'2024-02-29',category:'餐饮'})
  await api.post('/api/bills',{type:'支',amount:'0.20',bill_date:'2024-02-29',category:'餐饮'})
  await api.post('/api/bills',{type:'收',amount:'10.00',bill_date:'2024-03-01',category:'收入'})
  let s=await api.get('/api/bills/monthly?month=2024-02')
  assert.equal(s.expense,0.3);assert.equal(s.daily.length,29);assert.equal(s.daily[28].expense,0.3);assert.equal(s.categories[0].value,0.3)
  await api.put('/api/bills/'+b.id,{bill_date:'2024-03-02',amount:'1.00'})
  assert.equal((await api.get('/api/bills/monthly?month=2024-02')).expense,0.2)
  await api.del('/api/bills/'+b.id)
  assert.equal((await api.get('/api/bills/monthly?month=2024-03')).balance,10)
  s=await api.get('/api/bills/monthly?month=2026-02');assert.equal(s.daily.length,28);assert.equal(s.expense,0);assert.deepEqual(s.categories,[])
})
test('存储失败时状态回滚，不显示假保存',async () => {
  const {api,store}=fixture();await api.get('/api/notes');store.fail=true
  await assert.rejects(note(api),/disk full/);store.fail=false
  assert.deepEqual(await api.get('/api/notes'),[]);assert.deepEqual(await api.get('/api/tags'),[])
  assert.equal((await note(api)).id,1)
})
test('并发创建序列化，ID唯一且所有记录保留',async () => {
  const {api}=fixture();await Promise.all(Array.from({length:10},(_,i) => api.post('/api/todos',{title:'任务'+i})))
  const rows=await api.get('/api/todos');assert.equal(rows.length,10);assert.equal(new Set(rows.map(r => r.id)).size,10)
})
test('备份恢复全模块、关联、时间和单调ID序列',async () => {
  const {api,store}=fixture(), n=await note(api)
  const t=await api.post('/api/todos',{title:'已删除',note_id:n.id});await api.del('/api/todos/'+t.id)
  await api.post('/api/mindmaps',{title:'图',note_id:n.id,map_json:{format:'node_tree',data:{id:'r',topic:'根'}}})
  await api.post('/api/bills',{type:'收',amount:'12.34',bill_date:'2026-10-13'})
  const backup=await api.get('/api/personal/backup'), target=fixture();await target.api.post('/api/personal/backup',backup)
  assert.equal((await target.api.get('/api/mindmaps'))[0].source_note.id,n.id)
  assert.equal((await target.api.get('/api/bills/monthly?month=2026-10')).income,12.34)
  const restart=fixture(store.value);assert.equal((await restart.api.post('/api/todos',{title:'新任务'})).id,2)
  assert.equal((await target.api.get('/api/notes/'+n.id)).updated_at,n.updated_at)
  assert.equal(JSON.stringify(backup).includes('DEEPSEEK_API_KEY'),false)
})
test('非法备份拒绝，现有数据保持',async () => {
  const {api}=fixture(), n=await note(api), backup=await api.get('/api/personal/backup')
  backup.data.notes[0].notebook_id=999
  await assert.rejects(api.post('/api/personal/backup',backup),/不存在/)
  assert.equal((await api.get('/api/notes/'+n.id)).notebook_id,null)
  await assert.rejects(api.post('/api/personal/backup',{version:99}),/兼容/)
})
test('草稿在进程重新创建后保留，保存后可清理',async () => {
  const {api,store}=fixture();await api.put('/api/personal/draft',{note_id:null,draft:{title:'未保存',content_html:'<p>学习内容</p>',content_md:'学习内容',tags:[],notebook_id:null}})
  const restart=fixture(store.value);assert.equal((await restart.api.get('/api/personal/draft')).draft.title,'未保存')
  await restart.api.post('/api/notes',{title:'未保存',content_html:'<p>学习内容</p>'})
  assert.equal(await restart.api.get('/api/personal/draft'),null)
  const saved=fixture(restart.store.value)
  assert.equal(await saved.api.get('/api/personal/draft'),null)
})
test('AI为空提示、长文截取和本地协议',async () => {
  const {api}=fixture(), n=await api.post('/api/notes',{title:'AI',content_html:''})
  await assert.rejects(api.post('/api/ai/summary',{note_id:n.id}),/正文为空/)
  await api.put('/api/notes/'+n.id,{content_html:'<p>'+('Python学习。'.repeat(2000))+'</p>'})
  const result=await api.post('/api/ai/tags',{note_id:n.id});assert.equal(result.engine,'local');assert.equal(result.input_truncated,true)
})
test('个人版AI思维导图可预览并保存为独立导图',async () => {
  const {api}=fixture(), n=await api.post('/api/notes',{title:'课程复习',content_html:'<h1>第一章</h1><h2>重点</h2>'})
  const result=await api.post('/api/ai/mindmap',{note_id:n.id})
  assert.equal(result.engine,'local');assert.equal(result.map_json.data.topic,'课程复习');assert.ok(result.map_json.data.children.length)
  const saved=await api.post('/api/mindmaps',{title:n.title,note_id:n.id,map_json:result.map_json})
  assert.equal((await api.get('/api/mindmaps/'+saved.id)).source_note.id,n.id)
})
test('未写完的长标签草稿不会污染标签表或阻止重开',async () => {
  const {api,store}=fixture(), tag='尚未编辑完成'.repeat(10)
  await api.put('/api/personal/draft',{note_id:null,draft:{title:'草稿',content_html:'<p>内容</p>',tags:[tag],notebook_id:null}})
  const restart=fixture(store.value)
  assert.equal((await restart.api.get('/api/personal/draft')).draft.tags[0],tag)
  assert.deepEqual(await restart.api.get('/api/tags'),[])
})
test('读取失败不会重置数据，仍可从设置显式恢复备份',async () => {
  const source=fixture();await note(source.api);const backup=await source.api.get('/api/personal/backup')
  let saved=null
  const service=createPersonalService({load:async () => {throw new Error('corrupt')},save:async value => {saved=value}},content,async () => ({}))
  assert.equal((await service.request('/api/auth/me')).id,1)
  await assert.rejects(service.request('/api/notes'),/保留/);assert.equal(saved,null)
  await service.request('/api/personal/backup',{method:'POST',body:backup});assert.equal((await service.request('/api/notes')).length,1)
})

test('列表和搜索按需生成纯文本摘要，不写入个人数据',async () => {
  const {api,store}=fixture()
  const text='# 复习\n> **重点**\n- [[算法]]\n1. <b>例题</b>  __测试__ \t \x60示例\x60 *术语*'
  const media='![图](data:image/png;base64,ABC) data:text/plain,123 https://example.org ![a](https://example.org/a(b))'
  assert.equal(notePreview(text+' '+media),'复习 重点 算法 例题 测试 示例 术语')
  assert.equal(notePreview('😀'.repeat(101)),'😀'.repeat(100))
  await api.post('/api/notes',{title:'样例正文',content_md:text})
  await api.post('/api/notes',{title:'样例图片',content_md:media})
  for(const path of ['/api/notes?q=样例','/api/notes/search?q=样例']) {
    assert.ok((await api.get(path)).every(row => !('preview' in row)))
    const rows=await api.get(path+'&include_preview=1')
    assert.equal(rows.length,2)
    assert.ok(rows.every(row => !('content_md' in row || 'content_html' in row)))
    assert.equal(rows.find(row => row.title==='样例正文').preview,'复习 重点 算法 例题 测试 示例 术语')
    assert.ok(!('preview' in rows.find(row => row.title==='样例图片')))
  }
  assert.ok(!JSON.stringify(store.value).includes('"preview"'))
})
