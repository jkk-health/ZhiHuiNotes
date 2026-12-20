import {today} from '../utils/dates.js'

export function searchWorkspace(state,keyword) {
  const term=keyword.trim().toLowerCase()
  const groups={
    notes:[state.notes.filter(note => !note.is_deleted),['title','content_md']],
    todos:[state.todos,['title']],
    mindmaps:[state.mindmaps,['title']],
    flashcards:[state.flashcards,['front','back']],
  }
  return Object.fromEntries(Object.entries(groups).map(([group,[rows,fields]]) => [
    group,term ? rows.filter(row => fields.some(field => row[field].toLowerCase().includes(term)))
      .sort((a,b) => b.id-a.id).slice(0,6).map(row => ({id:row.id,title:row[fields[0]]})) : [],
  ]))
}

export function summarizeWorkspace(state,now) {
  const day=today(new Date(now)), month=day.slice(0,7)
  const end=Date.parse(day+'T00:00:00Z')
  const activity=new Map(Array.from({length:90},(_,index) => [
    new Date(end-(89-index)*86400000).toISOString().slice(0,10),0,
  ]))
  function mark(value) {
    const timestamp=Date.parse(value)
    if(!Number.isFinite(timestamp)) return
    const date=today(new Date(timestamp))
    if(activity.has(date)) activity.set(date,activity.get(date)+1)
  }
  const notes=state.notes.filter(note => !note.is_deleted), open=state.todos.filter(todo => !todo.done)
  let characters=0
  for(const note of notes) {
    for(const _ of note.content_md) characters++
    mark(note.updated_at)
  }
  for(const todo of state.todos) mark(todo.created_at)
  for(const card of state.flashcards) if(card.last_review_at!==null) mark(card.last_review_at)
  let income=0, expense=0
  for(const bill of state.bills) if(bill.bill_date.startsWith(month)) {
    if(bill.type==='收') income+=bill.amount_cents
    else expense+=bill.amount_cents
  }
  return {
    counts:{notes:notes.length,characters,open_todos:open.length,
      overdue_todos:open.filter(todo => todo.due_date!==null && todo.due_date<day).length,
      due_flashcards:state.flashcards.filter(card => card.due_at<=now).length,mindmaps:state.mindmaps.length},
    heatmap:[...activity].map(([date,count]) => ({date,count})),
    recent_notes:notes.sort((a,b) => b.updated_at.localeCompare(a.updated_at) || b.id-a.id).slice(0,5)
      .map(({id,title,updated_at}) => ({id,title,updated_at})),
    month_bill:{month,income:income/100,expense:expense/100,balance:(income-expense)/100},
  }
}
