import test from 'node:test'
import assert from 'node:assert/strict'
import { normalizeSchoolImport } from '../src/study/service.js'
import { importSchoolTimetable } from '../src/study/school-import.js'

const raw = () => ({
  adapterVersion: 'synthetic-school-1', semester: '2026-2027-1', complete: true, declaredCourseCount: 1,
  rows: [{ courseText: '[TEST01] 虚构导入课程', teachingGroupCode: 'TEST-GROUP', selectionStatus: '选中', scheduleText: '1-18单周 三[3-5] 虚构教学楼101；2,4,6周 五[6-7] 虚构教学楼202' }],
})

test('学校读取结果解析周次、单双周、多个时段，输入保持不变', () => {
  const value = raw(), before = structuredClone(value), result = normalizeSchoolImport(value)
  assert.equal(result.ok, true)
  assert.equal(result.counts.meetings, 2)
  assert.deepEqual(result.timetable.courses[0].meetings[0].weeks, [1,3,5,7,9,11,13,15,17])
  assert.equal(result.timetable.courses[0].meetings[0].day, 3)
  assert.deepEqual(value, before)
})
test('数量、完整性与学期校验失败时拒绝导入', () => {
  for (const patch of [{ complete: false }, { declaredCourseCount: 2 }, { semester: '2025-2026-1' }, { rows: [] }]) {
    assert.throws(() => normalizeSchoolImport({ ...raw(), ...patch }))
  }
})
test('只接受最小课程字段，不接受账号、会话或完整网页', () => {
  for (const key of ['account', 'cookie', 'html']) assert.throws(() => normalizeSchoolImport({ ...raw(), [key]: 'synthetic' }))
  const value = raw(); value.rows[0].teacher = '虚构教师'
  assert.throws(() => normalizeSchoolImport(value))
})
test('课程文字含可执行标记时拒绝，未识别安排保留为待核对', () => {
  const unsafe = raw(); unsafe.rows[0].courseText = '[TEST01] <img src=x onerror=x>'
  assert.throws(() => normalizeSchoolImport(unsafe))
  const unparsed = raw(); unparsed.rows[0].scheduleText = '等待学校排课'
  const result = normalizeSchoolImport(unparsed)
  assert.deepEqual(result.timetable.courses[0].pendingSchedules, ['等待学校排课'])
  assert.equal(result.counts.meetings, 0)
})
test('原生取消只返回空结果；成功返回待确认预览', async () => {
  assert.equal(await importSchoolTimetable({ importTimetable: async () => ({ cancelled: true }) }), null)
  const result = await importSchoolTimetable({ importTimetable: async () => ({ cancelled: false, raw: raw() }) })
  assert.equal(result.timetable.courses[0].name, '虚构导入课程')
})
test('原生异常和无效返回不会伪造成功结果', async () => {
  await assert.rejects(importSchoolTimetable({ importTimetable: async () => { throw Error('网络失败') } }), /网络失败/)
  for (const value of [null, {}, { cancelled: false, raw: {} }]) {
    await assert.rejects(importSchoolTimetable({ importTimetable: async () => value }))
  }
})
