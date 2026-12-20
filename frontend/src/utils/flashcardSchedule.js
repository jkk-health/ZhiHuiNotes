import { fsrs,Rating } from 'ts-fsrs'

const scheduler=fsrs({enable_fuzz:false})
export const ratings=[
  [Rating.Again,'重来'],[Rating.Hard,'困难'],[Rating.Good,'良好'],[Rating.Easy,'简单'],
]

export function rateFlashcard(card,rating,now=new Date()) {
  const result=scheduler.next({
    due:card.due_at,last_review:card.last_review_at===null ? undefined : card.last_review_at,
    stability:card.stability,difficulty:card.difficulty,elapsed_days:card.elapsed_days,
    scheduled_days:card.scheduled_days,learning_steps:card.learning_steps,
    reps:card.reps,lapses:card.lapses,state:card.state,
  },now,rating).card
  const {due,last_review,...progress}=result
  return {rating,...progress,due_at:due.toISOString(),last_review_at:last_review.toISOString()}
}
