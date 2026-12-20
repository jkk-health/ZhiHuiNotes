import { test, expect } from '@playwright/test'

test('Wave 3 · 设置分段键盘切换不丢草稿，离开时可取消或放弃', async ({page}) => {
  const group = page.locator('.settings-group-trigger')
  await expect(group).toHaveCount(4)
  await expect(page.locator('.settings-group-trigger[aria-expanded=false]')).toHaveCount(4)
  await page.getByRole('button', {name:'设置分组：显示模式'}).click()
  await page.getByLabel('显示模式：黑夜', {exact:true}).click()
  const personal = page.getByRole('tab', {name:'个性化'})
  await personal.focus()
  for (const [key,name] of [['ArrowRight','数据与备份'], ['End','AI 助手'], ['Home','个性化']]) {
    await page.keyboard.press(key)
    const selected = page.getByRole('tab', {name, selected:true})
    await expect(selected).toBeFocused()
    await expect(page.getByRole('tabpanel', {name})).toBeVisible()
  }
  await expect(page.getByLabel('显示模式：黑夜', {exact:true})).toHaveAttribute('aria-pressed','true')
  const notes = page.getByRole('link', {name:'笔记', exact:true})
  await notes.click()
  const dialog = page.getByRole('dialog', {name:'修改尚未保存'})
  await dialog.getByRole('button',{name:'取消'}).click()
  await expect(page).toHaveURL(/\/settings$/)
  await expect(page.locator('html')).toHaveAttribute('data-theme','dark')
  await notes.click()
  await dialog.getByRole('button',{name:'放弃修改'}).click()
  await expect(page).toHaveURL(/\/notes/)
  await expect(page.locator('html')).toHaveAttribute('data-theme','light')
})

// Sample the composited surface, not a translucent panel's bare background-color.
async function settingRatios(page) {
  const frame = await page.screenshot({
    animations:'disabled', scale:'css',
    style:'.settings-panel * { -webkit-text-fill-color: transparent !important }'
  })
  return page.evaluate(async data => {
    const image = new Image()
    image.src = 'data:image/png;base64,' + data
    await image.decode()
    const canvas = document.createElement('canvas')
    canvas.width = image.width
    canvas.height = image.height
    const ctx = canvas.getContext('2d')
    ctx.drawImage(image,0,0)
    const luminance = rgb => rgb.map(v => v/255)
      .map(v => v <= .04045 ? v/12.92 : ((v+.055)/1.055)**2.4)
      .reduce((total,v,i) => total + v*[.2126,.7152,.0722][i], 0)
    return ['.settings-tabs [aria-selected=true]', '#settings-theme-heading .settings-group-caption',
      '#settings-theme-content .settings-choice[aria-pressed=true]', '#settings-theme-content .settings-help']
      .map(selector => {
        const el = document.querySelector(selector)
        const rect = el.getBoundingClientRect()
        const x = Math.floor(rect.left+6), y = Math.floor(rect.top+rect.height/2)
        if (x < 0 || y < 0 || x >= image.width || y >= image.height) throw Error('采样点不可见：'+selector)
        const bg = luminance(Array.from(ctx.getImageData(x,y,1,1).data.slice(0,3)))
        const fg = luminance(getComputedStyle(el).color.match(/\d+/g).slice(0,3).map(Number))
        return { selector, ratio:(Math.max(fg,bg)+.05)/(Math.min(fg,bg)+.05) }
      })
  },frame.toString('base64'))
}

test('Wave 3 · 手机轻量紧凑模式三主题预览、对比度与保存栏对齐', async ({page}) => {
  await page.getByRole('button', {name:'设置分组：布局与效果'}).click()
  await page.getByLabel('紧凑布局').check()
  await page.getByLabel('毛玻璃效果').selectOption('lite')
  await page.getByRole('button', {name:'设置分组：显示模式'}).click()
  for (const [name,theme] of [['黑夜','dark'], ['护眼','eye'], ['浅色','light']]) {
    const choice = page.getByLabel('显示模式：'+name,{exact:true})
    await choice.click()
    await expect(page.locator('html')).toHaveAttribute('data-theme',theme)
    await expect(page.locator('html')).toHaveAttribute('data-effects','lite')
    await expect(page.locator('html')).toHaveAttribute('data-compact','true')
    await expect(page.locator('#settings-theme-content [aria-pressed=true]')).toHaveCount(1)
    await expect(choice).toHaveAttribute('aria-pressed','true')
    for (const {selector,ratio} of await settingRatios(page)) {
      expect(ratio,theme+' '+selector).toBeGreaterThanOrEqual(4.5)
    }
  }
  const buttons = page.locator('.settings-save-bar button')
  const [discard,save] = await buttons.evaluateAll(nodes => nodes.map(el => el.getBoundingClientRect().toJSON()))
  expect(discard.top).toEqual(save.top)
  expect(discard.height).toEqual(save.height)
  expect(discard.height).toBeGreaterThanOrEqual(44)
  expect(Math.abs(discard.width-save.width)).toBeLessThanOrEqual(1)
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
})

test('Wave 3 · 系统配色变化保留手动预览，仅跟随系统时联动', async ({page}) => {
  const root = page.locator('html')
  await page.getByRole('button', {name:'设置分组：显示模式'}).click()
  await page.getByLabel('显示模式：护眼', {exact:true}).click()
  await page.emulateMedia({colorScheme:'dark'})
  await page.waitForFunction(() => matchMedia('(prefers-color-scheme: dark)').matches)
  await expect(root).toHaveAttribute('data-theme','eye')
  await page.getByLabel('显示模式：跟随系统', {exact:true}).click()
  await expect(root).toHaveAttribute('data-theme','dark')
  await page.emulateMedia({colorScheme:'light'})
  await expect(root).toHaveAttribute('data-theme','light')
  await page.emulateMedia({colorScheme:'dark'})
  await expect(root).toHaveAttribute('data-theme','dark')
  await page.getByRole('button',{name:'放弃个性化修改'}).click()
  await expect(root).toHaveAttribute('data-theme','light')
})
