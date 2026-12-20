function indexNotes(notes) {
  const index = new Map()
  for (const note of notes) {
    if (!index.has(note.title)) index.set(note.title, [])
    index.get(note.title).push(note)
  }
  return index
}

function* links(note, index) {
  const seen = new Set()
  for (const match of note.content_md.matchAll(/\[\[([^\[\]\r\n]{1,200})\]\]/gu)) {
    const title = match[1].trim()
    if (!title || seen.has(title)) continue
    seen.add(title)
    yield {title, targets:index.get(title) ?? [], match}
  }
}

export function backlinks(notes, id) {
  const index = indexNotes(notes), outgoing = [], incoming = [], unresolved = []
  for (const note of notes) {
    for (const {title, targets, match} of links(note, index)) {
      if (note.id === id) {
        if (targets.length !== 1) unresolved.push({title, reason:targets.length ? 'ambiguous' : 'missing'})
        else if (targets[0].id !== id) outgoing.push({id:targets[0].id, title})
      } else if (targets.length === 1 && targets[0].id === id) {
        const excerpt = note.content_md.slice(Math.max(0, match.index-35), match.index+match[0].length+35).trim().replace(/\s+/g,' ')
        incoming.push({id:note.id, title:note.title, excerpt})
      }
    }
  }
  return {outgoing, incoming, unresolved}
}

export function noteGraph(state, notes) {
  const index = indexNotes(notes), nodes = new Map(), edges = []
  function add(kind, target_id, label) {
    const id = `${kind}:${target_id}`
    if (!nodes.has(id)) nodes.set(id, {id, kind, label, target_id, weight:1})
    return id
  }
  function connect(source, target, kind) {
    edges.push({source, target, kind})
    nodes.get(source).weight++
    nodes.get(target).weight++
  }
  const notesByTag = new Map()
  for (const note of notes) {
    add('note', note.id, note.title)
    for (const tag of note.tags) {
      if (!notesByTag.has(tag)) notesByTag.set(tag, [])
      notesByTag.get(tag).push(note.id)
    }
  }
  for (const note of notes) {
    for (const {targets} of links(note, index)) {
      if (targets.length === 1 && targets[0].id !== note.id) connect('note:'+note.id,'note:'+targets[0].id,'wikilink')
    }
  }
  for (const tag of state.tags) for (const noteId of notesByTag.get(tag.name) ?? []) {
    connect('note:'+noteId, add('tag',tag.id,tag.name), 'tag')
  }
  for (const [kind, items] of [['todo',state.todos],['mindmap',state.mindmaps]]) {
    for (const item of items) if (nodes.has('note:'+item.note_id)) {
      connect('note:'+item.note_id, add(kind,item.id,item.title), 'link')
    }
  }
  return {nodes:[...nodes.values()], edges}
}
