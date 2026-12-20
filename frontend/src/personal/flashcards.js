const DAY=86400000
export const BATCH_LIMIT=20
export const FRONT_LIMIT=500, BACK_LIMIT=2000

function trimmed(value,label,max) {
  if(typeof value!=='string' || !value.trim() || [...value.trim()].length>max) throw new Error(label+'格式无效')
  return value.trim()
}

export function cardText(item) {
  if(!item || typeof item!=='object' || Array.isArray(item)) throw new Error('闪卡必须是 JSON 对象')
  return {front:trimmed(item.front,'问题',FRONT_LIMIT),back:trimmed(item.back,'答案',BACK_LIMIT)}
}

function time(value) {
  if(typeof value!=='string' || !/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$/.test(value) || value<'1900') {
    throw new Error('复习时间必须为 UTC 时间')
  }
  const instant=new Date(value)
  if(!Number.isFinite(+instant) || instant.toISOString()!==value) throw new Error('复习时间无效')
  return +instant
}

function bounded(data,field,min,max,integer=true) {
  const value=data[field]
  if(!(integer ? Number.isInteger(value) : Number.isFinite(value)) || value<min || value>max) {
    throw new Error(field+' 超出允许范围')
  }
  return value
}

export function initialSchedule(now) {
  return {due_at:now,state:0,stability:0,difficulty:0,elapsed_days:0,scheduled_days:0,learning_steps:0,
    reps:0,lapses:0,last_review_at:null,last_rating:null}
}

function reviewedSchedule(data,rating) {
  const interval=time(data.due_at)-time(data.last_review_at)
  if(interval<=0 || interval>36500*DAY) throw new Error('下次到期时间无效')
  const reps=bounded(data,'reps',1,2147483646)
  return {
    due_at:data.due_at,last_review_at:data.last_review_at,last_rating:rating,reps,
    state:bounded(data,'state',1,3),stability:bounded(data,'stability',0.001,36500,false),
    difficulty:bounded(data,'difficulty',1,10,false),elapsed_days:bounded(data,'elapsed_days',0,36500),
    scheduled_days:bounded(data,'scheduled_days',0,36500),learning_steps:bounded(data,'learning_steps',0,10),
    lapses:bounded(data,'lapses',0,reps),
  }
}

export function reviewFields(card,data,now) {
  const rating=bounded(data,'rating',1,4)
  const schedule=reviewedSchedule(data,rating)
  if(schedule.reps!==card.reps+1) throw new Error('复习进度已更新，请刷新后再试')
  if(data.last_review_at<card.due_at || time(data.last_review_at)>time(now)+300000) throw new Error('复习时间无效')
  bounded(data,'lapses',card.lapses,card.lapses+Number(rating===1))
  return {...schedule,updated_at:now}
}

export function storedCard(row,noteId) {
  time(row.created_at);time(row.updated_at)
  let schedule
  if(row.state===0) {
    schedule=initialSchedule(row.created_at)
    if(Object.keys(schedule).some(key => schedule[key]!==row[key])) throw new Error('新闪卡的复习进度无效')
  } else {
    schedule=reviewedSchedule(row,bounded(row,'last_rating',1,4))
    if(row.last_review_at<row.created_at) throw new Error('复习时间无效')
  }
  return {id:row.id,user_id:1,note_id:noteId,...cardText(row),...schedule,created_at:row.created_at,updated_at:row.updated_at}
}
