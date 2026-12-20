// Local study workspace. School login is isolated in the Android importer.
// The MIT reference algorithms are attributed separately in ./vendor/LICENSE.
import ClassroomCore from './vendor/classroom-core.js'
import PersonalTimetable from './vendor/personal-timetable.js'
import HtmlTimetableReader from './vendor/henu-excel-import.js'

export {ClassroomCore,PersonalTimetable}
const CAMPUS='金明校区', SEMESTER='2026-2027-1', FIRST_MONDAY='2026-08-31'
const MAX_BYTES=4*1024*1024, MAX_FILE_BYTES=10*1024*1024
const MAX_ROOMS=1000, MAX_EVENTS=20000
let spreadsheetPromise
const clone=value => JSON.parse(JSON.stringify(value))
const fail=message => {throw new Error(message)}
const object=value => value!==null && typeof value==='object' && !Array.isArray(value)
const integer=(value,min,max) => Number.isInteger(value) && value>=min && value<=max
const bytes=value => new TextEncoder().encode(JSON.stringify(value)).length
const compact=value => String(value??'').replace(/\s/g,'')
function plain(value,label,max=200,empty=false) {
  if(typeof value!=='string' || value.length>max || (!empty && !value.trim()) || /[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f]/.test(value) || /<\s*\/?\s*[a-z!]/i.test(value)) fail(label+'必须为有效纯文本')
  return value.trim()
}
function calendar(value,label='日期') {
  if(typeof value!=='string' || !/^\d{4}-\d{2}-\d{2}$/.test(value)) fail(label+'格式无效')
  const parsed=new Date(value+'T00:00:00Z')
  if(!Number.isFinite(parsed.getTime()) || parsed.toISOString().slice(0,10)!==value) fail(label+'无效')
  return value
}
function exportedAt(value,max=40) {
  plain(value,'数据时间',max)
  if(!/^\d{4}-\d{2}-\d{2}(?:(?:T| )\d{2}:\d{2}(?::\d{2}(?:\.\d{1,6})?)?(?:Z|[+-]\d{2}:\d{2})?)?$/.test(value)) fail('数据时间格式无效')
  calendar(value.slice(0,10),'导出日期')
  const time=/(?:T| )(\d{2}):(\d{2})(?::(\d{2}))?/.exec(value)
  if(time && (+time[1]>23 || +time[2]>59 || +(time[3]||0)>59)) fail('导出时间无效')
  if(!Number.isFinite(Date.parse(value.replace(' ','T')))) fail('导出时间无效')
  return value
}
function weeks(value) {
  if(!Array.isArray(value) || !value.length || value.length>18 || value.some((n,i) => !integer(n,1,18) || (i>0 && n<=value[i-1]))) fail('教学周必须为 1—18 的有序唯一整数')
  return [...value]
}
function timetable(value) {
  if(!PersonalTimetable.validateTimetable(value).ok) fail('个人课表格式、学期或字段无效')
  exportedAt(value.importedAt,64)
  const result=clone(value)
  function checkText(item) {
    if(typeof item==='string') plain(item,'课表文字',10000,true)
    else if(Array.isArray(item)) item.forEach(checkText)
    else if(object(item)) Object.values(item).forEach(checkText)
  }
  checkText(result)
  return result
}
export function validateClassroomDataset(value) {
  if(!object(value) || value.version!==1 || value.school!=='henu' || !['金明校区','明伦校区','开封校区'].includes(value.campus) || value.semester!==SEMESTER || value.firstMonday!==FIRST_MONDAY || value.maxWeek!==18 || !Array.isArray(value.rooms) || !value.rooms.length || value.rooms.length>MAX_ROOMS) fail('教室数据必须为河南大学开封校区 2026—2027 第一学期的完整占用数据')
  if(value.demo!==undefined && typeof value.demo!=='boolean') fail('演示数据标记必须为布尔值')
  const ids=new Set();let eventCount=0
  const rooms=value.rooms.map(room => {
    if(!object(room) || (!['金明校区','明伦校区'].includes(room.campus) || (value.campus!=='开封校区' && room.campus!==value.campus)) || !integer(room.floor,1,99) || !Array.isArray(room.events) || room.events.length>2000) fail('教室字段或校区无效')
    const id=plain(room.id,'教室 ID',200)
    if(ids.has(id)) fail('教室 ID 不能重复')
    ids.add(id)
    if(room.capacity!==undefined && room.capacity!==null && !integer(room.capacity,0,10000)) fail('教室容量无效')
    const events=room.events.map(event => {
      if(!object(event) || !integer(event.day,1,7) || !['regular','noon'].includes(event.session) || !integer(event.start,1,event.session==='noon'?2:13) || !integer(event.end,event.start,event.session==='noon'?2:13)) fail('课程占用星期、节次或时段无效')
      if(++eventCount>MAX_EVENTS) fail('课程占用数据过多')
      return {day:event.day,weeks:weeks(event.weeks),start:event.start,end:event.end,session:event.session}
    })
    return {id,campus:room.campus,building:plain(room.building,'楼栋',100),name:plain(room.name,'教室名称',100),code:plain(room.code??'','教室编号',100,true),floor:room.floor,capacity:room.capacity??null,type:plain(room.type??'普通教室','教室类型',100),events}
  })
  const result={version:1,school:'henu',campus:value.campus,semester:SEMESTER,firstMonday:FIRST_MONDAY,maxWeek:18,exportedAt:exportedAt(value.exportedAt),rooms}
  if(value.demo!==undefined) result.demo=value.demo
  if(bytes(result)>MAX_BYTES) fail('教室数据超过 4 MB，请减少重复记录')
  return result
}
export function createStudyState() {return {version:1,timetable:null,classrooms:null,favorites:[]}}
export function normalizeSchoolImport(raw) {
  if (!object(raw) || bytes(raw)>512*1024 || Object.keys(raw).some(key => !['adapterVersion','semester','complete','declaredCourseCount','rows'].includes(key))) fail('学校返回的课程数据无效，请重新导入')
  if (!Array.isArray(raw.rows) || raw.rows.some(row => !object(row) || Object.keys(row).some(key => !['courseText','teachingGroupCode','selectionStatus','scheduleText'].includes(key)))) fail('学校返回了无法识别的课程字段，请重试或使用课表文件导入')
  const result=PersonalTimetable.normalizeImport(raw)
  if (!result.ok) fail('没有识别到完整的本学期个人课表，请重试或导入学校导出的文件')
  result.timetable=timetable(result.timetable)
  return result
}
export function validateStudyState(value) {
  if(!object(value) || value.version!==1 || !Object.hasOwn(value,'timetable') || !Object.hasOwn(value,'classrooms') || !Array.isArray(value.favorites) || value.favorites.length>MAX_ROOMS) fail('学习工作区格式无效')
  if(Object.keys(value).some(key => !['version','timetable','classrooms','favorites'].includes(key))) fail('学习工作区包含未知字段')
  const result={version:1,timetable:value.timetable===null?null:timetable(value.timetable),classrooms:value.classrooms===null?null:validateClassroomDataset(value.classrooms),favorites:[]}
  const known=new Set(result.classrooms?.rooms.map(room => room.id)||[])
  for(const id of value.favorites) {
    plain(id,'收藏教室 ID',200)
    if(!known.has(id)) fail('收藏引用了不存在的教室')
    if(result.favorites.includes(id)) fail('收藏教室 ID 不能重复')
    result.favorites.push(id)
  }
  if(bytes(result)>MAX_BYTES) fail('学习工作区超过 4 MB')
  return result
}
async function fileBytes(file) {
  if(!file || typeof file.arrayBuffer!=='function' || !Number.isInteger(file.size) || file.size<=0 || file.size>MAX_FILE_BYTES) fail('请选择不超过 10 MB 的课表文件')
  const data=new Uint8Array(await file.arrayBuffer())
  if(!data.length || data.length>MAX_FILE_BYTES || data.length!==file.size) fail('课表文件未完整读取')
  return data
}
function fileKind(file) {
  const kind=/\.([a-z0-9]+)$/i.exec(file.name||'')?.[1]?.toLowerCase()
  if(!['xls','xlsx','json'].includes(kind)) fail('仅支持 XLS、XLSX 或本应用格式的 JSON；暂不支持截图、PDF 和 CSV')
  return kind
}
function parseJson(data) {
  try{return JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(data))}
  catch(_){fail('JSON 编码或格式无效')}
}
async function workbook(data) {
  try {
    spreadsheetPromise??=Promise.all([import('xlsx'),import('xlsx/dist/cpexcel.full.mjs')]).then(([library,codepages]) => {library.set_cptable(codepages);return library})
    const XLSX=await spreadsheetPromise
    const result=XLSX.read(data,{type:'array',cellFormula:false,cellHTML:false,cellDates:false,sheetRows:50001})
    if(!result.SheetNames.length || result.SheetNames.length>30) fail('工作表数量无效')
    return result.SheetNames.map(name => {
      const sheet=result.Sheets[name],range=sheet['!ref']
      if(!range) return {rows:[],merges:[]}
      const extent=XLSX.utils.decode_range(range)
      if(extent.e.r>50000 || extent.e.c>200) fail('工作表范围过大')
      return {rows:XLSX.utils.sheet_to_json(sheet,{header:1,raw:false,defval:'',blankrows:true}),merges:sheet['!merges']||[]}
    })
  }catch(error){if(error.message==='工作表范围过大' || error.message==='工作表数量无效') throw error;fail('Excel 文件无法读取，请重新导出完整课表')}
}
const required=['上课班级代码','课程','选课状态','上课时间地点']
function readPersonalWorkbook(sheets) {
  const content=sheets.flatMap(sheet => sheet.rows).map(row => row.join(' ')).join('\n')
  if(!compact(content).includes('河南大学学生个人课表')) fail('这不是河南大学学生个人课表')
  const semesters=[...content.matchAll(/(\d{4})\s*[-—－]\s*(\d{4})\s*学年\s*第\s*([一二三])\s*学期/g)]
  if(!semesters.length || semesters.some(m => m[1]!=='2026'||m[2]!=='2027'||m[3]!=='一')) fail('当前支持 2026—2027 学年第一学期')
  const rows=[];let found=false
  for(const sheet of sheets) {
    let columns=null
    for(let rowIndex=0;rowIndex<sheet.rows.length;rowIndex++) {
      const cells=sheet.rows[rowIndex],names=cells.map(compact)
      if(required.every(name => names.filter(n => n===name).length===1)) {columns=names;found=true;continue}
      if(!columns || !names.some(Boolean)) continue
      const joined=cells.join(' ')
      if(/课程门数\s*[:：]|第\s*\d+\s*页\s*共\s*\d+\s*页/.test(joined)) {columns=null;continue}
      if(sheet.merges.some(m => m.s.r<=rowIndex && m.e.r>=rowIndex && (m.s.r!==m.e.r || m.s.c!==m.e.c))) fail('课程数据存在合并单元格，请导出列表课表')
      const field=name => String(cells[columns.indexOf(name)]??'').trim()
      if(!['选中','已选中'].includes(compact(field('选课状态')))) fail('课表包含未确认的选课状态')
      rows.push({courseText:field('课程').replace(/\s+/g,' '),teachingGroupCode:compact(field('上课班级代码')),selectionStatus:'选中',scheduleText:field('上课时间地点').replace(/\r?\n/g,';')})
      if(rows.length>500) fail('课程数量超出支持范围')
    }
  }
  if(!found) fail('没有找到个人课表的四个必需列，请导出列表课表')
  const counts=[...content.matchAll(/课程门数\s*[:：]\s*(\d+)/g)].map(m => +m[1])
  if((!counts.length&&!rows.length) || counts.some(n => n!==rows.length)) fail('读取课程数与学校声明不一致，原课表未改变')
  const preview=PersonalTimetable.normalizeImport({adapterVersion:'zhihui-henu-sheetjs-1',semester:SEMESTER,complete:true,declaredCourseCount:rows.length,rows})
  if(!preview.ok) fail('个人课表课程字段无效或重复')
  if(!counts.length) preview.issues.push({kind:'export_no_total',row:0,segment:0})
  return preview
}
export async function readTimetableFile(file) {
  const kind=fileKind(file),data=await fileBytes(file)
  let preview
  if(kind==='json') {
    if(data.length>512*1024) fail('个人课表 JSON 不能超过 512 KB')
    const value=parseJson(data)
    if(value?.schemaVersion===1) {
      const normalized=timetable(value)
      const issues=normalized.courses.flatMap((course,row) => course.pendingSchedules.map((_,segment) => ({kind:'unknown_schedule',row:row+1,segment:segment+1})))
      const meetings=normalized.courses.flatMap(course => course.meetings)
      preview={ok:true,timetable:normalized,issues,counts:{courses:normalized.courses.length,meetings:meetings.length,missingLocation:meetings.filter(m => !m.location).length}}
    }else preview=PersonalTimetable.normalizeImport(value)
  }else {
    const prefix=new TextDecoder('latin1').decode(data.subarray(data[0]===0xef&&data[1]===0xbb&&data[2]===0xbf?3:0,2500))
    if(/^\s*(?:<!doctype\s+html|<html\b)/i.test(prefix)) {
      if(typeof DOMParser==='undefined') fail('HTML-XLS 导入需要浏览器环境')
      const result=HtmlTimetableReader.read(data,new DOMParser())
      if(!result.ok) fail(result.message)
      preview=result.preview
    }else preview=readPersonalWorkbook(await workbook(data))
  }
  if(!preview?.ok) fail('没有识别到完整的本学期个人课表，原课表未改变')
  preview.timetable=timetable(preview.timetable)
  return preview
}
function parseWeeks(text,parity='') {
  const numbers=new Set()
  for(const part of text.replace(/，/g,',').replace(/[－—–~～]/g,'-').replace(/\s/g,'').split(',')) {
    if(!/^\d+(?:-\d+)?$/.test(part)) fail('教室课表中有无法识别的教学周')
    const [start,other]=part.split('-').map(Number),end=other??start
    if(!integer(start,1,18) || !integer(end,start,18)) fail('教室课表教学周超出 1—18 周')
    for(let n=start;n<=end;n++) if(!parity || n%2===(parity==='单'?1:0)) numbers.add(n)
  }
  return weeks([...numbers].sort((a,b) => a-b))
}
// Adapted from import_schedule.py in the same MIT reference commit.
// This importer deliberately needs only Jinming, not both Kaifeng campuses.
function readClassroomWorkbook(sheets) {
  const rooms=[];let current=null,removedCount=0,exportDate=null,sawSemester=false,sawWeekdays=false
  for(const sheet of sheets) for(const row of sheet.rows) {
    const header=String(row[0]??'').trim()
    if(header.startsWith('河南大学')) {
      if(!/2026\s*[-—－]\s*2027\s*学年\s*第一学期/.test(header)) fail('教室课表当前仅支持 2026—2027 学年第一学期')
      sawSemester=true
      const stamp=header.match(/\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}(?::\d{2})?/)
      if(stamp) exportDate=exportedAt(stamp[0].replace(/\s+/g,' '))
      current=null;continue
    }
    if(/^校区\s*[:：]/.test(header)) {
      const campus=header.replace(/^校区\s*[:：]\s*/,'').trim();current=null
      if(campus!==CAMPUS) {removedCount++;continue}
      const field=(index,label) => {
        // The school's labels vary, while the verified export columns remain fixed.
        const cell=String(row[index]??'').trim(),match=/^[^:：]{1,30}\s*[:：]\s*(.+)$/.exec(cell)
        if(!match) fail('教室信息缺少'+label+'，请提供学校完整导出文件')
        return match[1].trim()
      }
      const raw=field(6,'教室'),capacity=/[（(](\d+)[)）]$/.exec(raw),name=capacity?raw.slice(0,capacity.index).trim():raw
      const number=/(\d{3,4})(?=\D*$)/.exec(name)
      if(!number) fail('无法推算教室楼层，请改用 JSON 并明确填写 floor')
      const code=number[1],floor=+code.slice(-3,-2)
      if(!integer(floor,1,9)) fail('教室编号楼层需要人工确认，请使用 JSON 明确填写 floor')
      current={id:CAMPUS+'/'+name,campus:CAMPUS,building:field(2,'教学楼'),type:field(4,'教室类型'),name,code,floor,capacity:capacity?+capacity[1]:null,events:[]}
      rooms.push(current);if(rooms.length>MAX_ROOMS) fail('教室数量过多')
      continue
    }
    if(!current) continue
    const dayHeaders=row.slice(2,9).map(compact)
    if(dayHeaders.some(value => /^星期/.test(value))) {
      if(dayHeaders.length!==7 || dayHeaders.some((value,index) => value!==['星期一','星期二','星期三','星期四','星期五','星期六','星期日'][index] && !(index===6 && value==='星期天'))) fail('教室星期列顺序无效，请提供完整导出课表')
      sawWeekdays=true;continue
    }
    for(let column=2;column<9;column++) {
      const cell=String(row[column]??'').trim()
      if(!cell) continue
      for(const line of cell.split(/\r?\n/).map(s => s.trim()).filter(Boolean)) {
        const matches=[...line.matchAll(/\[([^\]]+)\]周\s*(?:([单双])周\s*)?(中午)?(\d+)(?:-(\d+))?节/g)]
        // Never ignore a second arrangement just because the first one parsed.
        if(!matches.length || (line.match(/\[[^\]]*\]周/g)||[]).length!==matches.length) fail('教室课表有未识别的课程安排，未覆盖旧数据')
        for(const [,weekText,parity,noon,start,end] of matches) {
          current.events.push({day:column-1,weeks:parseWeeks(weekText,parity),start:+start,end:+(end||start),session:noon?'noon':'regular'})
          if(current.events.length>2000) fail('单间教室课程占用过多')
        }
      }
    }
  }
  if(!sawSemester || !exportDate || !sawWeekdays || !rooms.length) fail('未找到金明校区的完整教室课表、星期列或导出时间')
  return {dataset:validateClassroomDataset({version:1,school:'henu',campus:CAMPUS,semester:SEMESTER,firstMonday:FIRST_MONDAY,maxWeek:18,exportedAt:exportDate,rooms}),removedCount}
}
export async function readClassroomFile(file) {
  const kind=fileKind(file),data=await fileBytes(file)
  if(kind!=='json') return readClassroomWorkbook(await workbook(data))
  const value=parseJson(data)
  if(!object(value) || !Array.isArray(value.rooms) || value.rooms.length>MAX_ROOMS) fail('教室 JSON 格式无效')
  if(value.rooms.some(room => !object(room) || typeof room.campus!=='string')) fail('教室 JSON 缺少校区字段')
  const rooms=value.rooms.filter(room => value.campus==='开封校区' || room.campus===(value.campus||CAMPUS))
  return {dataset:validateClassroomDataset({...value,rooms}),removedCount:value.rooms.length-rooms.length}
}
export function classroomTemplate() {
  return {version:1,school:'henu',campus:CAMPUS,semester:SEMESTER,firstMonday:FIRST_MONDAY,maxWeek:18,exportedAt:'2026-10-13',demo:true,rooms:[
    {id:'demo-A',campus:CAMPUS,building:'示例教学楼',name:'示例-A（虚构）',code:'A',floor:1,capacity:60,type:'示例教室',events:[{day:2,weeks:[7],start:1,end:2,session:'regular'}]},
    {id:'demo-B',campus:CAMPUS,building:'示例教学楼',name:'示例-B（虚构）',code:'B',floor:3,capacity:40,type:'示例教室',events:[]}
  ]}
}
