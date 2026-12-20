import { test, expect } from '@playwright/test'
import fs from 'node:fs/promises'
const school = 'https://xk.henu.edu.cn'
const report = '/wsxk/xkjg.ckdgxsxdkchj_data10319.jsp'
const raw = {
  adapterVersion: 'synthetic-school-1', semester: '2026-2027-1', complete: true, declaredCourseCount: 1,
  rows: [{ courseText: '[TEST01] 虚构教务导入课程', teachingGroupCode: 'TEST-GROUP', selectionStatus: '选中', scheduleText: '1-18周 三[3-5] 虚构教学楼101' }],
}
const reportHtml = (count=1, semester='2026-2027', status='选中') =>
  '<html><body><h1>河南大学学生个人课表</h1><p>' + semester + '学年第一学期</p><table><tr><td>课程</td><td>上课班级代码</td><td>选课状态</td><td>上课时间地点</td><td>教师</td></tr><tr><td>[TEST01] 虚构教务导入课程</td><td>TEST-GROUP</td><td>' + status + '</td><td>1-18周 三[3-5] 虚构教学楼101</td><td>虚构教师不应被提取</td></tr></table><p>课程门数：' + count + '</p><p>第1页 共1页</p></body></html>'
const adapter = () => fs.readFile('public/school/henu-schedule-adapter.js', 'utf8')

test('真实浏览器识别学校嵌套框架并切换列表，只返回课程字段', async ({ page }) => {
  const pages = {
    '/frame/homes.action': '<html><body><div id="collapseJW"><button data-code="S203" onclick="document.getElementById(\'frmDesk\').src=\'/frame/jw/teacherstudentmenu.jsp?menucode=S203\'">教学安排</button></div><iframe id="frmDesk"></iframe></body></html>',
    '/frame/jw/teacherstudentmenu.jsp': '<html><body><iframe src="/student/xkjg.wdkb.jsp?menucode=S20301"></iframe></body></html>',
    '/student/xkjg.wdkb.jsp': '<html><body><input id="cxfs_lb" type="radio" onclick="document.getElementById(\'list\').src=\'' + report + '\'"><iframe id="list"></iframe></body></html>',
    [report]: reportHtml(),
  }
  await page.route(school + '/**', route => route.fulfill({ contentType: 'text/html; charset=utf-8', body: pages[new URL(route.request().url()).pathname] || '<html><body></body></html>' }))
  await page.goto(school + '/frame/homes.action')
  await page.addScriptTag({ content: await adapter() })
  expect(await page.evaluate(() => HenuScheduleAdapter.prepare(document).stage)).toBe('opening-menu')
  await expect.poll(() => page.evaluate(() => HenuScheduleAdapter.prepare(document).stage)).toBe('reading')
  await expect.poll(() => page.evaluate(() => HenuScheduleAdapter.extract(document).complete)).toBe(true)
  const result = await page.evaluate(() => HenuScheduleAdapter.extract(document))
  expect(result.rows).toEqual(raw.rows)
  expect(JSON.stringify(result)).not.toContain('教师')
})
test('不完整课程、错误学期和未选中课程返回可区分错误', async ({ page }) => {
  await page.route(school + '/**', route => route.fulfill({ contentType: 'text/html', body: reportHtml() }))
  await page.goto(school + report); await page.addScriptTag({ content: await adapter() })
  for (const [html, code] of [[reportHtml(2), 'incomplete_table'], [reportHtml(1,'2025-2026'),'unsupported_semester'], [reportHtml(1,'2026-2027','未选中'),'unsupported_selection_status']]) {
    await page.setContent(html)
    expect(await page.evaluate(() => HenuScheduleAdapter.extract(document).errorCode)).toBe(code)
  }
})
test('课表表格出现在其他来源时不读取', async ({ page }) => {
  await page.goto('/study'); await page.setContent(reportHtml()); await page.addScriptTag({ content: await adapter() })
  expect(await page.evaluate(() => HenuScheduleAdapter.prepare(document).stage)).toBe('unsupported-page')
  expect(await page.evaluate(() => HenuScheduleAdapter.extract(document).errorCode)).toBe('not_timetable')
})
test('多页报告必须读齐全部页面，缺页时拒绝导入', async ({ page }) => {
  const first=reportHtml(2).replace('第1页 共1页','第1页 共2页')
  const second=reportHtml(2).replace('[TEST01]','[TEST02]').replace('第1页 共1页','第2页 共2页')
  const full=first.replace('</body></html>',second.slice(second.indexOf('<table'),second.indexOf('</body>'))+'</body></html>')
  await page.route(school+'/**',route=>route.fulfill({contentType:'text/html; charset=utf-8',body:full}))
  await page.goto(school+report); await page.addScriptTag({content:await adapter()})
  const result=await page.evaluate(()=>HenuScheduleAdapter.extract(document))
  expect(result.complete).toBe(true); expect(result.rows).toHaveLength(2)
  await page.setContent(first)
  expect(await page.evaluate(()=>HenuScheduleAdapter.extract(document).errorCode)).toBe('incomplete_table')
})

async function mockNative(page) {
  await page.addInitScript(({raw}) => {
    window.CapacitorCustomPlatform = { name: 'android' }
    window.__schoolResult = { cancelled: false, raw }
    window.Capacitor = {
      PluginHeaders: [
        { name: 'PersonalStore', methods: ['load','save','appearance','aiSettings'].map(name => ({name,rtype:'promise'})) },
        { name: 'SchoolTimetable', methods: [{name:'importTimetable',rtype:'promise'}] },
      ],
      nativePromise: async (plugin, method, payload) => {
        if (plugin === 'SchoolTimetable') {
          if (window.__schoolFailure) throw Error(window.__schoolFailure)
          return window.__schoolResult
        }
        if (method === 'load') return { state: JSON.parse(sessionStorage.getItem('synthetic-native-state') || 'null') }
        if (method === 'save') { sessionStorage.setItem('synthetic-native-state', JSON.stringify(payload.state)); return {} }
        if (method === 'aiSettings') return { hasKey: false }
        if (method === 'appearance') return {}
        throw Error('Unexpected synthetic native method')
      },
    }
  }, {raw})
  await page.goto('/study')
  await expect(page.getByRole('heading',{name:'先把课表带过来',exact:true})).toBeVisible()
}
const workspace = page => page.evaluate(async () => (await import('/src/api.js')).api.get('/api/study'))
test('原生桥接读取先预览，确认后持久化；重新登录同步保护修改', async ({ page }) => {
  await mockNative(page)
  for (const [name,width] of [['mobile',390],['desktop',1440]]) {
    await page.setViewportSize({width,height:900})
    await fs.mkdir('../.impeccable/review/school-import',{recursive:true})
    await page.screenshot({path:'../.impeccable/review/school-import/'+name+'.png',fullPage:true})
    expect(await page.evaluate(() => document.documentElement.scrollWidth<=innerWidth)).toBe(true)
  }
  await page.getByRole('button',{name:'登录教务导入课表',exact:true}).click()
  const preview = page.getByRole('dialog',{name:'确认导入个人课表',exact:true})
  await expect(preview).toContainText('河南大学教务系统 · 本次登录读取')
  expect((await workspace(page)).timetable).toBeNull()
  await preview.getByRole('button',{name:'确认保存课表',exact:true}).click()
  await expect(page.getByText('个人课表已保存。',{exact:true})).toBeVisible()
  await page.getByRole('button',{name:'本周课表',exact:true}).click()
  await page.getByRole('button',{name:/虚构教务导入课程.*点击编辑/}).click()
  const editor=page.getByRole('dialog',{name:'编辑课程',exact:true})
  await editor.getByLabel('课程名称',{exact:true}).fill('我的本地修改')
  await editor.getByRole('button',{name:'保存课程修改',exact:true}).click()
  const before=await workspace(page)
  await page.getByRole('button',{name:'登录教务同步课表',exact:true}).click()
  await preview.getByRole('button',{name:'确认保存课表',exact:true}).click()
  expect((await workspace(page)).timetable.overrides).toEqual(before.timetable.overrides)
  await page.reload()
  await expect(page.getByRole('button',{name:'登录教务同步课表',exact:true})).toBeVisible()
  expect((await workspace(page)).timetable.overrides).toEqual(before.timetable.overrides)
})
test('取消、网络失败和非法读取保留原课表，文件导入继续可用', async ({ page }) => {
  await mockNative(page)
  await page.getByRole('button',{name:'登录教务导入课表',exact:true}).click()
  await page.getByRole('dialog').getByRole('button',{name:'取消导入',exact:true}).click()
  const before = await workspace(page)
  await page.evaluate(() => {window.__schoolResult={cancelled:true}})
  await page.getByRole('button',{name:'登录教务导入课表',exact:true}).click()
  await expect(page.getByText('已取消教务导入，原课表保持不变。',{exact:true})).toBeVisible()
  await page.evaluate(() => {window.__schoolFailure='教务网络连接失败，请重试'})
  await page.getByRole('button',{name:'登录教务导入课表',exact:true}).click()
  await expect(page.getByRole('alert')).toContainText('教务网络连接失败')
  await page.evaluate(() => {window.__schoolFailure='';window.__schoolResult={cancelled:false,raw:{}}})
  await page.getByRole('button',{name:'登录教务导入课表',exact:true}).click()
  await expect(page.getByRole('alert')).toContainText('无法识别的课程字段')
  expect(await workspace(page)).toEqual(before)
  const chooser = page.waitForEvent('filechooser')
  await page.getByRole('button',{name:'导入个人课表',exact:true}).click()
  await (await chooser).setFiles([])
})
