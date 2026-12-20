import test from 'node:test'
import assert from 'node:assert/strict'
import * as XLSX from 'xlsx'
import {createStudyState,validateStudyState,validateClassroomDataset,readTimetableFile,readClassroomFile,ClassroomCore,PersonalTimetable,classroomTemplate} from '../src/study/service.js'

const copy=value => JSON.parse(JSON.stringify(value))
const file=(data,name='classrooms.json') => {
  const raw=typeof data==='string'?new TextEncoder().encode(data):data instanceof Uint8Array?data:new TextEncoder().encode(JSON.stringify(data))
  return {name,size:raw.length,arrayBuffer:async () => raw.buffer.slice(raw.byteOffset,raw.byteOffset+raw.byteLength)}
}
const fixture=() => {
  const data=classroomTemplate();delete data.demo
  data.rooms[0].name='测试101';data.rooms[1].name='测试301'
  return data
}
const options={date:'2026-10-13',start:'09:40',end:'10:00',mode:'balanced'}
function excelFile(rows,type='xls') {
  const sheet=XLSX.utils.aoa_to_sheet(rows),book=XLSX.utils.book_new()
  XLSX.utils.book_append_sheet(book,sheet,'synthetic')
  return file(new Uint8Array(XLSX.write(book,{type:'array',bookType:type==='xls'?'biff8':'xlsx'})),'synthetic.'+type)
}
const weekHeader=['','','星期一','星期二','星期三','星期四','星期五','星期六','星期日']
const roomHeader=(campus,name='金明综合楼5203(80)') => ['校区：'+campus,'','教学楼：金明综合楼','','教室类型：普通教室','','教室：'+name]
const classroomRows=() => [
  ['河南大学 2026-2027学年第一学期 教室课表 2026-10-13 08:30'],
  roomHeader('明伦校区','测试101(50)'),weekHeader,['','','[1-18]周 1-2节'],
  roomHeader('金明校区'),weekHeader,['','','[1-18]周 单周 1-2节','[1-18]周 双周 中午1-2节']
]
const rawPersonal=rows => ({adapterVersion:'synthetic-1',semester:'2026-2027-1',complete:true,declaredCourseCount:rows.length,rows})
const course=(name='高等数学',scheduleText='1-18周 一[1-2] 金明综合楼5203') => ({courseText:'[MATH01] '+name,teachingGroupCode:'G1',selectionStatus:'选中',scheduleText})

test('学习工作区缺省为空，每次返回独立对象',() => {
  assert.deepEqual(createStudyState(),{version:1,timetable:null,classrooms:null,favorites:[]})
  const first=createStudyState();first.favorites.push('x');assert.equal(createStudyState().favorites.length,0)
})
test('示例教室明确标记为虚构，不包含真实校园数据',() => {
  const data=classroomTemplate()
  assert.equal(data.demo,true);assert.ok(data.rooms.every(room => room.name.includes('示例')&&room.name.includes('虚构')))
  assert.equal(validateStudyState({...createStudyState(),classrooms:data}).classrooms.demo,true)
})
test('工作区白名单保留业务字段，去除额外内容，校验过程不修改输入',() => {
  const state={...createStudyState(),classrooms:fixture(),favorites:['demo-A']}
  state.classrooms.secret='not kept';state.classrooms.rooms[0].link='javascript:evil';state.classrooms.rooms[0].events[0].teacher='private'
  const before=copy(state),normalized=validateStudyState(state)
  assert.deepEqual(state,before);assert.equal('secret' in normalized.classrooms,false)
  assert.equal('link' in normalized.classrooms.rooms[0],false);assert.equal('teacher' in normalized.classrooms.rooms[0].events[0],false)
  assert.deepEqual(normalized.favorites,['demo-A'])
})
test('未知收藏或缺少数据不能默默清空或保留非法引用',() => {
  assert.throws(() => validateStudyState({...createStudyState(),favorites:['missing']}),/不存在/)
  assert.throws(() => validateStudyState({...createStudyState(),classrooms:fixture(),favorites:['unknown']}),/不存在/)
  assert.throws(() => validateStudyState({version:0,timetable:null,classrooms:null,favorites:[]}),/格式无效/)
  assert.throws(() => validateStudyState({...createStudyState(),classrooms:fixture(),favorites:['demo-A','demo-A']}),/重复/)
  assert.throws(() => validateStudyState({...createStudyState(),unknown:'unsafe'}),/未知字段/)
})
test('教室元信息拒绝错误学期、版本、首周、日期、校区和周数',() => {
  for(const patch of [{version:2},{school:'other'},{semester:'2025-2026-2'},{firstMonday:'2026-09-01'},{maxWeek:30},{campus:'明伦校区'},{exportedAt:'2026-02-30'},{exportedAt:'2026-10-13 25:10'},{demo:'true'}]) {
    assert.throws(() => validateClassroomDataset({...fixture(),...patch}))
  }
})
test('教室 ID 唯一，纯文本与楼层容量范围有效',() => {
  for(const patch of [{id:'demo-B'},{id:'x'.repeat(201)},{name:'x'.repeat(101)},{name:'<script>alert(1)</script>'},{floor:0},{floor:100},{floor:1.5},{capacity:-1},{capacity:10001},{campus:'明伦校区'}]) {
    const data=fixture();Object.assign(data.rooms[0],patch);assert.throws(() => validateClassroomDataset(data))
  }
  const data=fixture();data.rooms[0].floor=99;data.rooms[0].capacity=10000
  assert.equal(validateClassroomDataset(data).rooms[0].floor,99)
})
test('教室数量和占用总数设上限，拒绝过大工作区',() => {
  const data=fixture(),room=copy(data.rooms[0]),event=copy(room.events[0])
  data.rooms=Array.from({length:1001},(_,i) => ({...room,id:'r'+i,events:[]}))
  assert.throws(() => validateClassroomDataset(data),/完整占用数据/)
  data.rooms=Array.from({length:11},(_,i) => ({...room,id:'r'+i,events:Array.from({length:2000},() => event)}))
  assert.throws(() => validateClassroomDataset(data),/占用数据过多/)
})
test('占用事件拒绝超范围周次、重复周次、倒序节次和未知时段',() => {
  for(const patch of [{day:0},{day:8},{weeks:[0]},{weeks:[19]},{weeks:[7,7]},{weeks:[8,7]},{weeks:[]},{start:0},{end:14},{start:3,end:2},{session:'unknown'},{session:'noon',start:1,end:3}]) {
    const data=fixture();Object.assign(data.rooms[0].events[0],patch);assert.throws(() => validateClassroomDataset(data))
  }
})
test('JSON 导入只保留金明教室，不要求同时提供明伦校区',async () => {
  const data=fixture(),foreign={...copy(data.rooms[0]),id:'minglun-1',campus:'明伦校区'}
  data.rooms.push(foreign)
  const result=await readClassroomFile(file(data))
  assert.equal(result.removedCount,1);assert.equal(result.dataset.rooms.length,2)
  assert.equal((await readClassroomFile(file(fixture()))).removedCount,0)
})
test('XLS 真正二进制格式导入校区、单双周、中午节次和楼层',async () => {
  const result=await readClassroomFile(excelFile(classroomRows()))
  assert.equal(result.removedCount,1);assert.equal(result.dataset.rooms.length,1)
  const room=result.dataset.rooms[0]
  assert.equal(room.name,'金明综合楼5203');assert.equal(room.floor,2);assert.equal(room.capacity,80)
  assert.deepEqual(room.events[0].weeks,[1,3,5,7,9,11,13,15,17])
  assert.deepEqual(room.events[1].weeks,[2,4,6,8,10,12,14,16,18]);assert.equal(room.events[1].session,'noon')
})
test('XLSX 导入金明单校区；格式损坏和未知占用拒绝覆盖',async () => {
  const rows=classroomRows().slice(0,1).concat(classroomRows().slice(4))
  assert.equal((await readClassroomFile(excelFile(rows,'xlsx'))).dataset.rooms.length,1)
  const invalid=copy(rows);invalid[3][2]='时间未知'
  await assert.rejects(readClassroomFile(excelFile(invalid,'xlsx')),/未识别/)
  await assert.rejects(readClassroomFile(file('not excel','bad.xls')),/完整|Excel/)
})
test('同一单元格的多条安排全部读取，部分未知时不忽略占用',async () => {
  const rows=classroomRows()
  rows[6][2]='[1-18]周 单周 1-2节；[1-18]周 双周 3-4节'
  const result=await readClassroomFile(excelFile(rows,'xlsx'))
  assert.equal(result.dataset.rooms[0].events.length,3)
  rows[6][2]='[1-18]周 单周 1-2节；[1-18]周 时间未知'
  await assert.rejects(readClassroomFile(excelFile(rows,'xlsx')),/未识别/)
})
test('教室文件拒绝不完整星期列、无导出时间、错误学期和重复教室',async () => {
  for(const mutate of [rows => {rows[0][0]='河南大学 2026-2027学年第一学期'},rows => {rows[0][0]='河南大学 2025-2026学年第一学期 2026-10-13 08:30'},rows => {rows[5][3]='星期一'},rows => {rows.push(roomHeader('金明校区'),weekHeader)}]) {
    const rows=classroomRows();mutate(rows);await assert.rejects(readClassroomFile(excelFile(rows)))
  }
})
test('查询要求整个时段无课；精确边界允许相邻，跨一天与跨学期拒绝',() => {
  const data=fixture()
  assert.ok(ClassroomCore.recommend(data,options).results.some(result => result.room.id==='demo-A'))
  assert.ok(!ClassroomCore.recommend(data,{...options,start:'09:39'}).results.some(result => result.room.id==='demo-A'))
  assert.throws(() => ClassroomCore.recommend(data,{...options,start:'23:00',end:'01:00'}),/跨天/)
  assert.throws(() => ClassroomCore.recommend(data,{...options,date:'2027-01-05'}),/学期/)
})
test('中午单节保守按整个中午时段占用，不误报有课教室',() => {
  const data=fixture();data.rooms[0].events=[{day:2,weeks:[7],start:1,end:1,session:'noon'}]
  assert.ok(!ClassroomCore.recommend(data,{...options,start:'13:00',end:'13:30'}).results.some(r => r.room.id==='demo-A'))
})
test('推荐排序楼栋组优先，再收藏、楼层；较高楼层不声称实时人数',() => {
  const data=fixture();data.rooms[0].building='金明综合楼';data.rooms[1].building='计算机大楼'
  assert.equal(ClassroomCore.recommend(data,{...options,favorites:['demo-B'],mode:'high'}).results[0].room.id,'demo-A')
  data.rooms[1].building='金明综合楼'
  assert.equal(ClassroomCore.recommend(data,{...options,favorites:['demo-B'],mode:'low'}).results[0].room.id,'demo-B')
  assert.equal(ClassroomCore.recommend(data,{...options,mode:'low'}).results[0].room.floor,1)
  assert.equal(ClassroomCore.recommend(data,{...options,mode:'high'}).results[0].room.floor,3)
})
test('校区必须在数据中，关键词与收藏过滤可重复计算',() => {
  const data=fixture()
  assert.throws(() => ClassroomCore.recommend(data,{...options,campus:'明伦校区',keyword:'301'}),/请选择已导入的校区/)
  assert.equal(ClassroomCore.recommend(data,{...options,campus:'金明校区',keyword:'301'}).results[0].room.id,'demo-B')
  assert.equal(ClassroomCore.recommend(data,{...options,favorites:['demo-B'],onlyFavorites:true}).results.length,1)
  assert.equal(ClassroomCore.recommend(data,{...options,keyword:'不存在'}).results.length,0)
})
test('重叠区间合并、空闲区间与连续可用起点保持正确',() => {
  assert.deepEqual(ClassroomCore.mergeIntervals([{start:100,end:300},{start:150,end:200},{start:300,end:400}]),[{start:100,end:400}])
  assert.deepEqual(ClassroomCore.freeIntervals([{start:100,end:300}],0,400),[{start:0,end:100},{start:300,end:400}])
  const data=fixture();data.rooms[0].events=[{day:2,weeks:[7],start:1,end:5,session:'regular'},{day:2,weeks:[7],start:2,end:2,session:'regular'}]
  const result=ClassroomCore.recommend(data,{...options,start:'13:00',end:'14:00'}).results.find(r => r.room.id==='demo-A')
  assert.equal(result.availableStart,750)
})
test('个人课表保留明伦地点、线上原文字及缺地点，不按金明筛掉课程',async () => {
  const rows=[course('高等数学','1-18周 一[1-2] 明伦校区测试楼101'),{...course('线上课程','线上授课待通知'),teachingGroupCode:'G2'}]
  const preview=await readTimetableFile(file(rawPersonal(rows),'timetable.json'))
  assert.equal(preview.timetable.courses.length,2);assert.match(preview.timetable.courses[0].meetings[0].location,/明伦/)
  assert.equal(preview.timetable.courses[1].unscheduled,true);assert.deepEqual(preview.timetable.courses[1].pendingSchedules,['线上授课待通知'])
  assert.equal(preview.issues.length,1)
  const missing=await readTimetableFile(file(rawPersonal([course('缺地点','1-18周 二[3-4]')]),'timetable.json'))
  assert.equal(missing.counts.missingLocation,1)
})
test('个人 XLS/XLSX 列表导入校验课程总数与重复课程',async () => {
  const rows=[['河南大学学生个人课表 2026-2027学年第一学期'],['上课班级代码','课程','选课状态','上课时间地点'],['G1','[MATH01] 高等数学','已选中','1-18周 一[1-2] 明伦校区测试楼101'],['课程门数：1']]
  for(const type of ['xls','xlsx']) {
    const preview=await readTimetableFile(excelFile(rows,type));assert.equal(preview.counts.courses,1);assert.match(preview.timetable.courses[0].meetings[0].location,/明伦/)
  }
  const invalid=copy(rows);invalid[3][0]='课程门数：2'
  await assert.rejects(readTimetableFile(excelFile(invalid,'xlsx')),/声明不一致/)
  await assert.rejects(readTimetableFile(file(rawPersonal([course(),course()]),'table.json')),/完整/)
})
test('个人课表重新同步保留修改，真正冲突需要明确选择',async () => {
  const initial=(await readTimetableFile(file(rawPersonal([course()]),'table.json'))).timetable
  const key=initial.courses[0].key,meeting=initial.courses[0].meetings[0].key
  const edited=PersonalTimetable.applyEdit(initial,key,meeting,{location:'我的地点'})
  const unchanged=PersonalTimetable.prepareSync(edited,initial)
  assert.equal(unchanged.conflicts.length,0);assert.equal(PersonalTimetable.effectiveCourse(unchanged.draft,unchanged.draft.courses[0]).meetings[0].location,'我的地点')
  const changed=copy(initial);changed.courses[0].meetings[0].location='学校新地点'
  const prepared=PersonalTimetable.prepareSync(edited,changed)
  assert.equal(prepared.conflicts.length,1);assert.throws(() => PersonalTimetable.resolveSync(prepared,{}),/unresolved/)
  const kept=PersonalTimetable.resolveSync(prepared,{[prepared.conflicts[0].id]:'keep'})
  assert.equal(PersonalTimetable.effectiveCourse(kept,kept.courses[0]).meetings[0].location,'我的地点')
})
test('无效文件类型、超大文件和截断 JSON 不改动原状态',async () => {
  const saved=validateStudyState({...createStudyState(),classrooms:fixture()}),before=copy(saved)
  await assert.rejects(readClassroomFile(file('{}','screen.pdf')),/仅支持/)
  await assert.rejects(readClassroomFile({name:'big.xls',size:10*1024*1024+1,arrayBuffer:async () => new ArrayBuffer(1)}),/10 MB/)
  await assert.rejects(readClassroomFile(file('{','broken.json')),/JSON/)
  assert.deepEqual(saved,before)
})
