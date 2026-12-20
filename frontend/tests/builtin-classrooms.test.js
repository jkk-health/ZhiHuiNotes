import test from 'node:test'
import assert from 'node:assert/strict'
import { bundledClassrooms, isBundledClassrooms } from '../src/study/builtin-classrooms.js'
import { ClassroomCore as core, validateClassroomDataset, validateStudyState, readClassroomFile } from '../src/study/service.js'

test('内置快照完整保留两校区与导出时间，可保存及恢复收藏', () => {
  const d=bundledClassrooms
  assert.equal(d.exportedAt,'2026-10-03 21:46')
  assert.equal(d.rooms.length,246)
  assert.equal(d.rooms.reduce((n,r)=>n+r.events.length,0),3722)
  assert.equal(d.rooms.filter(r=>r.campus==='金明校区').length,153)
  assert.equal(d.rooms.filter(r=>r.campus==='明伦校区').length,93)
  assert.equal(d.rooms.filter(core.roomEnabled).length,235)
  const ids=['金明校区','明伦校区'].map(c=>d.rooms.find(r=>r.campus===c).id)
  const state={version:1,timetable:null,classrooms:d,favorites:ids}
  assert.deepEqual(validateStudyState(JSON.parse(JSON.stringify(state))),state)
  assert.equal(isBundledClassrooms(state.classrooms),true)
  const changed=structuredClone(d);changed.rooms[0].events=[]
  assert.equal(isBundledClassrooms(changed),false)
})

test('两个校区只返回完整时段无课的同校区教室，排除不开放楼栋', () => {
  for(const campus of ['金明校区','明伦校区']) {
    const result=core.recommend(bundledClassrooms,{campus,date:'2026-10-14',start:'09:00',end:'10:00',mode:'balanced'})
    assert.equal(result.campusTotal,campus==='金明校区'?142:93)
    for(const item of result.results) {
      assert.equal(item.room.campus,campus)
      assert(core.roomEnabled(item.room))
      assert(!core.dayEvents(item.room,result.week,result.scheduleDay).some(e=>e.start<600&&e.end>540))
    }
  }
  assert.throws(()=>core.recommend(bundledClassrooms,{campus:'其他校区',date:'2026-10-14',start:540,end:600}),/校区/)
})

test('JSON 支持明伦和完整两校区，拒绝单校区表混入另一校区',async () => {
  const d=structuredClone(bundledClassrooms)
  const file=value=>new File([JSON.stringify(value)],'rooms.json',{type:'application/json'})
  assert.equal((await readClassroomFile(file(d))).dataset.rooms.length,246)
  d.campus='明伦校区';d.rooms=d.rooms.filter(r=>r.campus===d.campus)
  assert.equal((await readClassroomFile(file(d))).dataset.rooms.length,93)
  d.rooms.push(bundledClassrooms.rooms.find(r=>r.campus==='金明校区'))
  assert.throws(()=>validateClassroomDataset(d),/校区/)
})
