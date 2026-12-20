import {expect} from '@playwright/test'
import {createStudyState,PersonalTimetable} from '../src/study/service.js'

export const courseDay = new Date('2026-10-13T03:00:00Z')
const imported=PersonalTimetable.normalizeImport({
  adapterVersion:'test',complete:true,semester:'2026-2027-1',declaredCourseCount:1,
  rows:[{courseText:'[DASH101] 概览验收课程',teachingGroupCode:'DASH-GROUP',
    selectionStatus:'选中',scheduleText:'1-18周 二[1-2] 测试教室'}],
},courseDay.toISOString())
if(!imported.ok || imported.counts.meetings!==1) throw new Error('概览验收课表夹具无有效排课')
export const schedule={...createStudyState(),timetable:imported.timetable}

export async function openPalette(page,shortcut='Control+k') {
  await page.keyboard.press(shortcut)
  const dialog=page.getByRole('dialog',{name:'全局搜索'})
  await expect(dialog.getByRole('combobox',{name:'搜索工作台'})).toBeFocused()
  return dialog
}

export async function chooseCommand(page,title,shortcut) {
  const dialog=await openPalette(page,shortcut)
  await dialog.getByRole('combobox').fill(title)
  await expect(dialog.getByRole('option',{name:title+' 命令',exact:true})).toBeVisible()
  await page.keyboard.press('Enter')
  await expect(dialog).toBeHidden()
}

export async function checkDashboard(page,width) {
  const heatmap=page.getByRole('img',{name:/近 90 天活跃热力图/})
  const chart=heatmap.locator('canvas')
  const bitmap=() => chart.evaluateAll(nodes => nodes.map(node => node.toDataURL()).join(''))
  await expect(page.getByRole('heading',{name:'概览',exact:true})).toBeVisible()
  await expect(page.getByRole('heading',{name:'本月收支'})).toBeVisible()
  await expect(page.getByText('概览验收课程',{exact:true})).toBeVisible()
  await expect(page.getByText(/待办完成日期未记录/)).toBeVisible()
  await expect(chart.first()).toBeVisible()
  await expect(page.locator('html')).toHaveAttribute('data-theme','light')
  let previous=await bitmap()
  for(const [theme,label,shortcut] of [['dark','黑夜','Control+k'],['eye','护眼','Meta+k'],['light','浅色','Control+k']]) {
    await chooseCommand(page,'切换到'+label+'模式',shortcut)
    await expect(page.locator('html')).toHaveAttribute('data-theme',theme)
    await expect.poll(bitmap).not.toEqual(previous)
    previous=await bitmap()
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width)
  }
}
