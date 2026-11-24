"""中文友好的混合排序：向量余弦 + 关键词/字符 n-gram（含 IDF 调权）。

不引 numpy / jieba：几千条切片的规模下，纯 Python 足够快，也让离线依赖
保持零新增。
"""
from array import array
import math
import re

CJK_RE = re.compile(r"[\u4e00-\u9fff]")
LATIN_RE = re.compile(r"[a-zA-Z0-9_+#.\-]{2,}")
STOP_CHARS = set("的了是在和有我你他她它这那什么怎吗呢吧啊呀就都也与及等对把被让给向从为以于而或但很更最不没要会能可个一上下中")


def decode_vector(blob: bytes | None):
    if not blob:
        return None
    vector = array("f")
    try:
        vector.frombytes(blob)
    except ValueError:
        return None
    return vector


def encode_vector(vector: list[float]) -> bytes:
    return array("f", (float(x) for x in vector)).tobytes()


def token_weights(text: str) -> dict[str, float]:
    """英文词 3 分、中文二元组 2 分、单字 0.5 分；虚词单字不计。"""
    text = (text or "").lower()
    weights: dict[str, float] = {}
    for word in LATIN_RE.findall(text):
        weights[word] = 3.0
    chars = CJK_RE.findall(text)
    for char in chars:
        if char not in STOP_CHARS:
            weights[char] = max(weights.get(char, 0), 0.5)
    for left, right in zip(chars, chars[1:]):
        if left in STOP_CHARS and right in STOP_CHARS:
            continue
        weights[left + right] = weights.get(left + right, 0) + 2.0
    return weights


def apply_idf(weights: dict[str, float], rows: list[dict]) -> dict[str, float]:
    """按切片集合的文档频率调权，压掉“什么/区别”这类高频噪音。"""
    if not weights or not rows:
        return weights
    docs = [_doc(row) for row in rows]
    total = len(docs)
    return {
        token: weight * (math.log((total + 1) / (sum(1 for doc in docs if token in doc) + 1)) + 1.0)
        for token, weight in weights.items()
    }


def _doc(row: dict) -> str:
    return f"{row.get('title', '')}\n{row.get('heading', '')}\n{row.get('text', '')}".lower()


def lexical_score(weights: dict[str, float], row: dict) -> float:
    if not weights:
        return 0.0
    doc = _doc(row)
    total = sum(weights.values())
    hit = sum(weight for token, weight in weights.items() if token in doc)
    return hit / total if total else 0.0


def cosine(query_vector, blob: bytes | None) -> float | None:
    vector = decode_vector(blob)
    if not vector or not query_vector or len(vector) != len(query_vector):
        return None
    dot = sum(a * b for a, b in zip(query_vector, vector))
    norm_q = math.sqrt(sum(a * a for a in query_vector))
    norm_v = math.sqrt(sum(b * b for b in vector))
    if not norm_q or not norm_v:
        return None
    return dot / (norm_q * norm_v)


def rank(
    rows: list[dict],
    query: str,
    query_vector: list[float] | None,
    *,
    top_k: int = 6,
    threshold: float = 0.05,
) -> list[dict]:
    if not rows or not (query or "").strip():
        return []

    weights = apply_idf(token_weights(query), rows)
    lowered = query.strip().lower()
    scored: list[dict] = []

    for row in rows:
        lex = lexical_score(weights, row)
        vec = cosine(query_vector, row.get("embedding")) if query_vector else None
        score = lex if vec is None else 0.65 * max(0.0, vec) + 0.35 * lex
        if lowered and lowered in (row.get("title") or "").lower():
            score += 0.12
        if score >= threshold:
            scored.append(
                {
                    "note_id": row["note_id"],
                    "title": row.get("title") or "",
                    "heading": row.get("heading") or "",
                    "text": row.get("text") or "",
                    "score": round(float(score), 4),
                    "lexical": round(lex, 4),
                    "vector": round(float(vec), 4) if vec is not None else None,
                }
            )

    scored.sort(key=lambda item: item["score"], reverse=True)
    if not scored:
        return []

    # 相对阈值 + 同篇最多两段：宁缺毋滥，避免噪音把上下文冲淡
    floor = max(threshold, scored[0]["score"] * (0.55 if query_vector is None else 0.4))
    picked: list[dict] = []
    per_note: dict[int, int] = {}
    for hit in scored:
        if hit["score"] < floor:
            break
        if per_note.get(hit["note_id"], 0) >= 2:
            continue
        per_note[hit["note_id"]] = per_note.get(hit["note_id"], 0) + 1
        picked.append(hit)
        if len(picked) >= top_k:
            break
    return picked
