"""Split markdown policy documents into chunks that can be searched and cited.

Chunk ids have the form ``<source>#<section-slug>:<n>``, for example
``fee_policy#5-hall-ticket-withholding:0``. The part before the colon is the
section id, which is what workflows and answers cite.
"""

from __future__ import annotations

from dataclasses import dataclass

from support_agent.rag.text import normalize_space, slugify, split_sentences


@dataclass(frozen=True)
class Chunk:
    id: str
    source: str
    source_title: str
    section: str
    text: str

    @property
    def section_id(self) -> str:
        return self.id.rsplit(":", 1)[0]


def document_title(text: str, source: str) -> str:
    for line in text.splitlines():
        if line.startswith("# "):
            return line[2:].strip()
    return source.replace("_", " ").title()


def chunk_markdown(
    text: str,
    source: str,
    *,
    max_chars: int = 500,
    overlap: int = 80,
) -> list[Chunk]:
    """Return the chunks of one markdown document, in document order."""
    title = document_title(text, source)
    chunks: list[Chunk] = []
    for heading, body in _split_sections(text, title):
        units = _section_units(body, max_chars)
        for chunk_text in _pack_units(units, max_chars=max_chars, overlap=overlap):
            chunks.append(_make_chunk(source, title, heading, chunk_text, chunks))
    return chunks


def _split_sections(text: str, default_heading: str) -> list[tuple[str, str]]:
    sections: list[tuple[str, str]] = []
    heading = default_heading
    lines: list[str] = []
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("#"):
            body = normalize_space(" ".join(lines))
            if body:
                sections.append((heading, body))
            lines = []
            heading = stripped.lstrip("#").strip()
            continue
        if stripped:
            lines.append(stripped)
    body = normalize_space(" ".join(lines))
    if body:
        sections.append((heading, body))
    return sections


def _section_units(body: str, max_chars: int) -> list[str]:
    units: list[str] = []
    for sentence in split_sentences(body):
        if len(sentence) <= max_chars:
            units.append(sentence)
        else:
            units.extend(_split_long_sentence(sentence, max_chars))
    return units


def _split_long_sentence(sentence: str, max_chars: int) -> list[str]:
    parts: list[str] = []
    current = ""
    for word in sentence.split():
        if not current:
            current = word
        elif len(current) + 1 + len(word) <= max_chars:
            current = f"{current} {word}"
        else:
            parts.append(current)
            current = word
    if current:
        parts.append(current)
    return parts


def _tail_overlap(units: list[str], overlap: int) -> list[str]:
    if overlap <= 0 or not units:
        return []
    selected: list[str] = []
    total = 0
    for unit in reversed(units):
        added = len(unit) if not selected else len(unit) + 1
        if total + added > overlap:
            break
        selected.append(unit)
        total += added
    selected.reverse()
    return selected


def _pack_units(units: list[str], *, max_chars: int, overlap: int) -> list[str]:
    packed: list[str] = []
    prev_units: list[str] = []
    i = 0
    while i < len(units):
        next_unit = units[i]
        overlap_units = _tail_overlap(prev_units, overlap)
        while overlap_units and len(" ".join([*overlap_units, next_unit])) > max_chars:
            overlap_units.pop(0)
        current = [*overlap_units, next_unit]
        cur_len = len(" ".join(current))
        i += 1
        while i < len(units) and cur_len + 1 + len(units[i]) <= max_chars:
            current.append(units[i])
            cur_len += 1 + len(units[i])
            i += 1
        packed.append(" ".join(current))
        prev_units = current
    return packed


def _make_chunk(
    source: str, title: str, heading: str, text: str, existing: list[Chunk]
) -> Chunk:
    section_id = f"{source}#{slugify(heading)}"
    index = sum(1 for c in existing if c.section_id == section_id)
    return Chunk(
        id=f"{section_id}:{index}",
        source=source,
        source_title=title,
        section=heading,
        text=text,
    )
