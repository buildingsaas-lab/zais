"""Split a source's text into passages small enough to embed and to quote to the LLM."""

MAX_CHUNK_CHARS = 1_500


def chunk_text(text: str, max_chars: int = MAX_CHUNK_CHARS) -> list[str]:
    """Whole paragraphs packed into chunks of at most `max_chars`; a longer paragraph is cut."""
    chunks: list[str] = []
    current = ""
    for paragraph in (p.strip() for p in text.split("\n")):
        if not paragraph:
            continue
        while len(paragraph) > max_chars:
            chunks += [current] if current else []
            current = ""
            chunks.append(paragraph[:max_chars])
            paragraph = paragraph[max_chars:]
        if current and len(current) + len(paragraph) + 1 > max_chars:
            chunks.append(current)
            current = ""
        current = f"{current}\n{paragraph}" if current else paragraph
    if current:
        chunks.append(current)
    return chunks
