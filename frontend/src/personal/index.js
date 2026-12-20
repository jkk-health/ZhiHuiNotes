import { createPersonalService } from './service'
import { repository } from './repository'
import { content } from './content'
import { generateAi } from './ai'
export const personalService=createPersonalService(repository,content,generateAi)
