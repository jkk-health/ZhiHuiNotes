import raw from './data/henu-classrooms.js'
import { validateClassroomDataset } from './service.js'

export const bundledClassrooms = validateClassroomDataset(raw)
const bundledSignature = JSON.stringify(bundledClassrooms)
export function isBundledClassrooms(value) {
  return Boolean(value && value.exportedAt === bundledClassrooms.exportedAt &&
    value.rooms?.length === bundledClassrooms.rooms.length && JSON.stringify(value) === bundledSignature)
}
