import {classroomTemplate} from '../src/study/service.js'
export const htmlTimetable=Buffer.from('<html><body><h1>河南大学学生个人课表</h1><p>2026-2027学年第一学期</p><p>课程门数：1</p><table><tr><td>上课班级代码</td><td>课程</td><td>选课状态</td><td>上课时间地点</td></tr><tr><td>DEMO-GROUP</td><td>[DEMO101] 学习模块示例课</td><td>选中</td><td>1-18周 二[1-2] 示例教室 A</td></tr></table></body></html>','utf-8')
export const personalFile={name:'personal-demo.xls',mimeType:'application/vnd.ms-excel',buffer:htmlTimetable}
export const roomFile={name:'classrooms-demo.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(classroomTemplate()))}
