import {expect} from '@playwright/test'
import {checkDashboard,courseDay,schedule} from './dashboard-flow.js'

async function checkHeadingIcon(page,path,title) {
  await expect(page.getByRole('heading',{name:title,exact:true})).toBeVisible()
  // The desktop navigation remains mounted (but hidden) on personal mobile.
  const paths=locator => locator.locator('svg path').evaluateAll(nodes => nodes.map(node => node.getAttribute('d')))
  const expected=await paths(page.locator('#desktop-nav a[href="'+path+'"]'))
  expect(expected.length).toBeGreaterThan(0)
  expect(await paths(page.locator('.zh-page-heading .zh-heading-symbol'))).toEqual(expected)
}

export async function checkDashboardFocus(page,local) {
  await page.clock.setFixedTime(courseDay)
  async function seed(path,data,method='post') {
    if(local) return local(page,path,method,data)
    expect((await page.request[method](path,{data})).ok()).toBe(true)
  }
  await seed('/api/study',schedule,'put')
  await seed('/api/flashcards',{front:'概览直达题',back:'进入复习'})
  await seed('/api/todos',{title:'逾期作业',due_date:'2020-01-01'})
  await seed('/api/todos',{title:'无日期作业'})
  await page.goto('/dashboard')
  await checkHeadingIcon(page,'/dashboard','概览')
  const focus=page.getByRole('region',{name:'今日安排'})
  const review=focus.getByRole('link',{name:/去复习/})
  const todos=focus.getByRole('link',{name:/未完成待办/})
  await expect(focus.getByText('概览验收课程',{exact:true})).toBeVisible()
  await expect(focus.getByRole('link',{name:'查看课表'})).toHaveAttribute('href','/study')
  await expect(review).toHaveText(/到期闪卡\s*1\s*张\s*去复习/)
  await expect(todos).toHaveText(/未完成待办\s*2\s*项.*逾期\s*1\s*项/)
  await expect(todos).toHaveAttribute('href','/todos')
  const metrics=page.locator('.dashboard-metrics .dashboard-metric')
  await expect(metrics.locator('span')).toHaveText(['笔记','笔记字数','未完成待办','逾期待办','到期闪卡','思维导图'])
  await expect(metrics.locator('strong')).toHaveText(['0','0','2','1','1','0'])
  expect(await metrics.evaluateAll(links => links.map(a => a.getAttribute('href'))))
    .toEqual(['/notes','/notes','/todos','/todos','/flashcards','/mindmaps'])
  await page.setViewportSize({width:390,height:844})
  await checkDashboard(page,390)
  await expect(review).toBeInViewport({ratio:1})
  await expect(todos).toBeInViewport({ratio:1})
  await review.click()
  await expect(page).toHaveURL(/\/flashcards$/)
  await checkHeadingIcon(page,'/flashcards','复习闪卡')
  await expect(page.getByRole('heading',{name:'待复习 1 张'})).toBeVisible()
  await expect(page.getByText('概览直达题',{exact:true}).first()).toBeVisible()
  await page.goto('/graph')
  await checkHeadingIcon(page,'/graph','知识图谱')
}
