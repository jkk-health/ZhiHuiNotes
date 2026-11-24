"""把笔记切成可检索的小块。

输入是后端清理后的纯文本（content_service.note_text），HTML 标签已经被
剥掉，所以这里同时兼容两种小标题来源：
- 历史 Markdown 正文：以 `#`/`##` 开头的行；
- 富文本正文：后端额外传入 headings 列表，按整行文本匹配。
"""
import re

HEADING_RE = re.compile(r"^\s{0,3}#{1,6}\s+(.+?)\s*#*\s*$")


def split_blocks(text: str) -> list[str]:
    """按空行切段；标题行单独成块，避免小标题黏在正文中间。"""
    blocks, buf = [], []
    for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if not line.strip():
            if buf:
                blocks.append("\n".join(buf).strip())
                buf = []
        elif HEADING_RE.match(line) or _looks_like_heading(line):
            if buf:
                blocks.append("\n".join(buf).strip())
                buf = []
            blocks.append(line.strip())
        else:
            buf.append(line)
    if buf:
        blocks.append("\n".join(buf).strip())
    return [b for b in blocks if b]


def _looks_like_heading(line: str) -> bool:
    """短行且以中文序号/章节词开头，视为小标题（富文本没有 # 标记时的兜底）。"""
    line = line.strip()
    if not 2 <= len(line) <= 30:
        return False
    return bool(re.match(r"^(第[一二三四五六七八九十\d]+[章节部分]|[一二三四五六七八九十]+、|\d+[.、])", line))


def chunk_text(
    title: str,
    text: str,
    *,
    size: int = 420,
    overlap: int = 80,
    headings: list[str] | None = None,
) -> list[dict]:
    """返回 [{"text": ..., "heading": ...}]；空笔记也返回一条（仅标题）。"""
    size = max(120, int(size))
    overlap = max(0, min(int(overlap), size // 2))
    text = (text or "").strip()
    if not text:
        return [{"text": "", "heading": ""}]

    known_headings = {h.strip() for h in (headings or []) if h and h.strip()}
    if known_headings:
        # 富文本没有 # 标记：把已知小标题单独成行，保证 heading 能带上
        normalized = []
        for line in text.split("\n"):
            if line.strip() in known_headings:
                normalized.extend(["", line.strip(), ""])
            else:
                normalized.append(line)
        text = "\n".join(normalized)

    chunks: list[dict] = []
    buf = ""
    heading = ""
    chunk_heading = ""  # 记录当前块起始时的小标题，避免短笔记被最后一个标题覆盖

    def flush():
        nonlocal buf, chunk_heading
        body = buf.strip()
        if body:
            chunks.append({"text": body, "heading": chunk_heading})
        buf = ""
        chunk_heading = ""

    for block in split_blocks(text):
        match = HEADING_RE.match(block)
        if match:
            heading = match.group(1).strip()[:200]
            block = heading
        elif block in known_headings:
            heading = block[:200]

        if not buf:
            chunk_heading = heading
        candidate = f"{buf}\n\n{block}".strip() if buf else block
        if buf and len(candidate) > size:
            flush()
            buf = block
            chunk_heading = heading
        else:
            buf = candidate

        while len(buf) > size:  # 单段超长：硬切，保留 overlap 上下文
            chunks.append({"text": buf[:size].strip(), "heading": chunk_heading})
            buf = buf[size - overlap :] if overlap else buf[size:]
            chunk_heading = heading

    flush()
    return chunks or [{"text": "", "heading": ""}]
