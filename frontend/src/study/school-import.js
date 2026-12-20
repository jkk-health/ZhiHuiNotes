import { Capacitor, registerPlugin } from '@capacitor/core'
import { normalizeSchoolImport } from './service.js'

const schoolPlugin = registerPlugin('SchoolTimetable')
export const schoolImportSupported = () => Capacitor.getPlatform() === 'android' && Capacitor.isPluginAvailable('SchoolTimetable')

// Native returns a draft. Only StudyView's existing confirmation writes the workspace.
export async function importSchoolTimetable(plugin = schoolPlugin) {
  const response = await plugin.importTimetable()
  if (response?.cancelled === true) return null
  if (!response || response.cancelled !== false) throw Error('教务导入没有返回完整结果，请重试或使用课表文件导入。')
  return normalizeSchoolImport(response.raw)
}
