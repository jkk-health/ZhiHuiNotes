import re
from collections import defaultdict

from app.models import Mindmap, Note, Tag, Todo, note_tag


WIKILINK = re.compile(r'\[\[([^\[\]\r\n]{1,200})\]\]')


def active_notes(user_id):
    return (Note.query.filter_by(user_id=user_id, is_deleted=False)
            .with_entities(Note.id, Note.title, Note.content_md).order_by(Note.id).all())


def title_index(notes):
    index = defaultdict(list)
    for note in notes:
        index[note.title].append(note)
    return index


def links(note, index):
    seen = set()
    for match in WIKILINK.finditer(note.content_md):
        title = match[1].strip()
        if not title or title in seen:
            continue
        seen.add(title)
        targets = index.get(title, ())
        yield title, targets, match


def backlinks(note_id, notes):
    index = title_index(notes)
    outgoing, incoming, unresolved = [], [], []
    for note in notes:
        for title, targets, match in links(note, index):
            if note.id == note_id:
                if len(targets) == 1:
                    if targets[0].id != note_id:
                        outgoing.append({'id': targets[0].id, 'title': title})
                else:
                    unresolved.append({'title': title, 'reason': 'ambiguous' if targets else 'missing'})
            elif len(targets) == 1 and targets[0].id == note_id:
                excerpt = note.content_md[max(0, match.start()-35):match.end()+35]
                incoming.append({'id': note.id, 'title': note.title, 'excerpt': ' '.join(excerpt.split())})
    return {'outgoing': outgoing, 'incoming': incoming, 'unresolved': unresolved}


def graph(user_id):
    notes = active_notes(user_id)
    index = title_index(notes)
    nodes, edges = {}, []

    def add(kind, item_id, label):
        node_id = f'{kind}:{item_id}'
        nodes.setdefault(node_id, {'id': node_id, 'kind': kind, 'label': label, 'target_id': item_id, 'weight': 1})
        return node_id

    def connect(source, target, kind):
        edges.append({'source': source, 'target': target, 'kind': kind})
        nodes[source]['weight'] += 1
        nodes[target]['weight'] += 1

    for note in notes:
        add('note', note.id, note.title)
    for note in notes:
        for _, targets, _ in links(note, index):
            if len(targets) == 1 and targets[0].id != note.id:
                connect(f'note:{note.id}', f'note:{targets[0].id}', 'wikilink')
    tags = (Tag.query.join(note_tag, note_tag.c.tag_id == Tag.id).filter(Tag.user_id == user_id)
            .with_entities(Tag.id, Tag.name, note_tag.c.note_id).order_by(Tag.id, note_tag.c.note_id))
    for tag_id, name, note_id in tags:
        if f'note:{note_id}' in nodes:
            connect(f'note:{note_id}', add('tag', tag_id, name), 'tag')
    for kind, model in (('todo', Todo), ('mindmap', Mindmap)):
        items = (model.query.filter_by(user_id=user_id).filter(model.note_id.is_not(None))
                 .with_entities(model.id, model.title, model.note_id).order_by(model.id))
        for item_id, title, note_id in items:
            if f'note:{note_id}' in nodes:
                connect(f'note:{note_id}', add(kind, item_id, title), 'link')
    return {'nodes': list(nodes.values()), 'edges': edges}
