from datetime import datetime, timedelta, timezone
import re

from app.services.api_utils import ApiError, text


FRONT_LIMIT = 500
BACK_LIMIT = 2000
BATCH_LIMIT = 20
PREVIEW_LIMIT = 8


def flashcard_id(value):
    if type(value) is not int or not 1 <= value <= 2147483646:
        raise ApiError('ID 必须是有效的正整数')
    return value


def timestamp():
    return datetime.now(timezone.utc).isoformat(timespec='milliseconds').replace('+00:00', 'Z')


def parse_timestamp(value):
    if not isinstance(value, str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z', value):
        raise ApiError('复习时间必须为 UTC 时间')
    try:
        point = datetime.fromisoformat(value)
    except ValueError as error:
        raise ApiError('复习时间无效') from error
    if point.year < 1900:
        raise ApiError('复习时间无效')
    return point


def bounded(data, field, minimum, maximum, integer=False):
    value = data.get(field)
    types = (int,) if integer else (int, float)
    if type(value) not in types or not minimum <= value <= maximum:
        raise ApiError(f'{field} 超出允许范围')
    return value


def review_fields(card, data, now):
    rating = bounded(data, 'rating', 1, 4, integer=True)
    reps = bounded(data, 'reps', 1, 2147483646, integer=True)
    if reps != card.reps + 1:
        raise ApiError('复习进度已更新，请刷新后再试', 409)
    reviewed = parse_timestamp(data.get('last_review_at'))
    due = parse_timestamp(data.get('due_at'))
    if (data['last_review_at'] < card.due_at
            or reviewed > parse_timestamp(now) + timedelta(minutes=5)
            or not timedelta(0) < due - reviewed <= timedelta(days=36500)):
        raise ApiError('复习时间或下次到期时间无效')
    lapses = bounded(data, 'lapses', card.lapses, card.lapses + int(rating == 1), integer=True)
    return {
        'last_rating': rating, 'reps': reps, 'lapses': lapses, 'last_review_at': data['last_review_at'],
        'due_at': data['due_at'], 'state': bounded(data, 'state', 1, 3, integer=True),
        'stability': bounded(data, 'stability', 0.001, 36500),
        'difficulty': bounded(data, 'difficulty', 1, 10),
        'elapsed_days': bounded(data, 'elapsed_days', 0, 36500, integer=True),
        'scheduled_days': bounded(data, 'scheduled_days', 0, 36500, integer=True),
        'learning_steps': bounded(data, 'learning_steps', 0, 10, integer=True),
        'updated_at': now,
    }


def card_text(item):
    if not isinstance(item, dict):
        raise ApiError('闪卡必须是 JSON 对象')
    return {'front': text(item.get('front'), '问题', FRONT_LIMIT),
            'back': text(item.get('back'), '答案', BACK_LIMIT)}


def preview_cards(items):
    if not isinstance(items, list) or not 1 <= len(items) <= PREVIEW_LIMIT:
        raise ValueError('invalid_response')
    try:
        clean = [card_text(item) for item in items]
    except ApiError as error:
        raise ValueError('invalid_response') from error
    unique = {tuple(item.values()): item for item in clean}
    return list(unique.values())


def local_cards(body):
    cards, section, lines, seen = [], '', [], set()

    def add(front, back):
        front, back = front.strip()[:FRONT_LIMIT].rstrip(), back.strip()[:BACK_LIMIT].rstrip()
        if front and back and (front, back) not in seen and len(cards) < PREVIEW_LIMIT:
            seen.add((front, back))
            cards.append({'front': front, 'back': back})

    for raw in body.splitlines():
        line = re.sub(r'^(?:[-*+•]|\d+[.)])\s+', '', raw.strip())
        heading = re.fullmatch(r'#{1,6}\s+(.+)', line)
        pair = re.fullmatch(r'([^:：]{1,120})[:：]\s*([^/\s].*)', line)
        if heading:
            add(section, '\n'.join(lines))
            section, lines = heading[1], []
        elif pair:
            add(pair[1], pair[2])
        elif line:
            lines.append(line)
    add(section, '\n'.join(lines))
    return cards
