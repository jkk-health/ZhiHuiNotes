import { test, expect } from '@playwright/test'

test.describe('Wave 3 待办', () => {
  test.beforeEach(async ({ page }) => {
    const username = 'todos_' + Date.now() + '_' + Math.random().toString(36).slice(2, 7)
    const res = await page.request.post('/api/auth/register', { data: { username, password: 'abc123456' } })
    expect(res.status()).toBe(201)
  })

  test('回车选词不提交，快录失败可重试，已写入但刷新失败不重复创建', async ({ page }) => {
    const loaded = page.waitForResponse('**/api/todos')
    await page.goto('/todos')
    await loaded
    await expect(page.getByText(/还没有待办/)).toBeVisible()
    const input = page.getByLabel('快速添加待办', { exact: true })
    const submit = page.getByRole('button', { name: '快速添加', exact: true })
    let posts = 0
    let blockList = true
    await page.route('**/api/todos', route => {
      if (route.request().method() === 'POST') {
        if (++posts === 1) return route.fulfill({ status: 503, json: { error: '模拟写入失败' } })
      } else if (blockList) return route.fulfill({ status: 503, json: { error: '模拟刷新失败' } })
      return route.continue()
    })
    await input.fill('   ')
    await input.press('Enter')
    await input.fill('复习')
    await input.dispatchEvent('keydown', { key: 'Enter', code: 'Enter', isComposing: true })
    // A non-empty draft during composition must remain idle, not start even a failed request.
    await expect(input).toBeEditable()
    await expect(page.getByRole('alert')).toHaveCount(0)
    expect(posts).toBe(0)
    await input.fill('  复习算法  ')
    await input.press('Enter')
    await expect(page.getByRole('alert')).toContainText('模拟写入失败')
    await expect(input).toHaveValue('  复习算法  ')
    await submit.click()
    const warning = page.getByRole('status').filter({ hasText: '待办已保存，但列表未能刷新' })
    await expect(warning).toContainText('模拟刷新失败')
    await expect(input).toHaveValue('')
    await expect(page.getByRole('alert')).toHaveCount(0)
    blockList = false
    await warning.getByRole('button', { name: '重试加载' }).click()
    await expect(warning).toHaveCount(0)
    await expect(page.getByRole('article')).toHaveCount(1)
    await expect(page.getByText('复习算法', { exact: true })).toBeVisible()
    await input.fill('检查笔记')
    await input.press('Enter')
    await expect(page.getByRole('article')).toHaveCount(2)
    expect(posts).toBe(3)
    const saved = await (await page.request.get('/api/todos')).json()
    expect(saved.map(row => row.title).sort()).toEqual(['复习算法', '检查笔记'])
  })

  test('按北京时间互斥分区，筛选与勾选时标题、计数和数据一致', async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 })
    // UTC is still the 15th, but the app's Beijing day has crossed midnight.
    await page.clock.setFixedTime(new Date('2026-12-15T16:30:00Z'))
    const rows = [
      { title: '已交报告', due_date: '2026-12-15', done: true },
      { title: '补交报告', due_date: '2026-12-15' },
      { title: '今天提交', due_date: '2026-12-16' },
      { title: '安排复盘' },
      { title: '准备演讲', due_date: '2026-12-17' },
      { title: '已整理笔记', done: true },
    ]
    for (const data of rows) expect((await page.request.post('/api/todos', { data })).status()).toBe(201)
    await page.goto('/todos')
    const filter = page.getByLabel('完成状态筛选')
    const check = async groups => {
      const headings = Object.entries(groups).map(([name, items]) => name + ' (' + items.length + ')')
      await expect(page.getByRole('heading', { level: 2 })).toHaveText(headings)
      await expect(page.getByRole('article')).toHaveCount(Object.values(groups).flat().length)
      for (const [name, items] of Object.entries(groups)) {
        const group = page.getByRole('region', { name: new RegExp('^' + name) })
        await expect(group.getByRole('article')).toHaveCount(items.length)
        for (const title of items) await expect(group.getByText(title, { exact: true })).toHaveCount(1)
      }
    }
    const overdue = ['补交报告'], open = ['今天提交', '安排复盘', '准备演讲'], done = ['已交报告', '已整理笔记']
    await check({ 已逾期: overdue, 待完成: open, 已完成: done })
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
    await filter.selectOption('0')
    await check({ 已逾期: overdue, 待完成: open })
    await page.getByRole('checkbox', { name: '完成补交报告' }).check()
    await check({ 待完成: open })
    await filter.selectOption('1')
    await check({ 已完成: [...overdue, ...done] })
    await filter.selectOption('')
    await check({ 待完成: open, 已完成: [...overdue, ...done] })
  })

  test('快录草稿和完整表单分别保护，离开时只保存当前编辑的内容', async ({ page }) => {
    await page.goto('/todos')
    const input = page.getByLabel('快速添加待办')
    await input.fill('先记下来')
    await page.getByRole('button', { name: '添加待办', exact: true }).click()
    await page.getByRole('dialog').getByRole('button', { name: '保存并继续' }).click()
    await expect(input).toHaveCount(0)
    await page.getByLabel('待办标题').fill('带日期的计划')
    await page.getByLabel('截止日期').fill('2027-03-16')
    await page.locator('.zh-sidebar').getByRole('link', { name: '笔记', exact: true }).click()
    await page.getByRole('dialog').getByRole('button', { name: '保存并继续' }).click()
    await expect(page).toHaveURL(url => url.pathname === '/notes')
    const saved = await (await page.request.get('/api/todos')).json()
    expect(saved).toHaveLength(2)
    expect(saved).toEqual(expect.arrayContaining([
      expect.objectContaining({ title: '先记下来', due_date: null }),
      expect.objectContaining({ title: '带日期的计划', due_date: '2027-03-16' }),
    ]))
  })
})
