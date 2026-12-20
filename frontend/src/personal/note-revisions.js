const MIB = 1024 * 1024
const HISTORY_BYTES = 16 * MIB
const STATE_WITH_HISTORY_BYTES = 60 * MIB
const utf8 = new TextEncoder()

export function snapshot(note) {
  return {title:note.title, content_html:note.content_html, content_md:note.content_md, tags:[...note.tags].sort()}
}

export function revisionSummary({id,note_id,title,created_at,content_md}) {
  return {id,note_id,title,created_at,char_count:[...content_md].length}
}

function bytes(value) {
  return utf8.encode(value).byteLength
}

export function rememberRevision(state, note, previous, next, now) {
  if (JSON.stringify(previous) === JSON.stringify(snapshot(note))) return
  next('note_revisions',{note_id:note.id,...previous,created_at:now()})
  const limit = Math.max(bytes(note.content_html),bytes(previous.content_html)) > MIB ? 5 : 20
  const expired = new Set(state.note_revisions.filter(row => row.note_id === note.id)
    .sort((a,b) => b.id-a.id).slice(limit).map(row => row.id))
  if (expired.size) state.note_revisions = state.note_revisions.filter(row => !expired.has(row.id))
}

export function fitHistory(state) {
  if (!state.note_revisions.length) return
  // Android serializes the whole save. Reserve headroom for the native JSON
  // representation while allowing saves with no history at the original limit.
  const withoutHistory = bytes(JSON.stringify({...state, note_revisions:[]}))
  const budget = Math.min(HISTORY_BYTES, STATE_WITH_HISTORY_BYTES-withoutHistory)
  let total = 0
  state.note_revisions = [...state.note_revisions].sort((a,b) => b.id-a.id).filter(row => {
    total += bytes(JSON.stringify(row))+1
    return total <= budget
  }).reverse()
}
