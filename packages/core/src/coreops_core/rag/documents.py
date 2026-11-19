"""Load the synthetic company documents and split them into citable chunks (plan section 4).

Documents are markdown with a small front matter block (title, slug, version, synthetic). They
are split on H2 and H3 headings, so a chunk never crosses a section; a section longer than
MAX_TOKENS is split on paragraph boundaries with an overlap of about OVERLAP_TOKENS. The
"Synthetic document" banner is not chunked (it is shown on the document page instead).

Token counts are estimated (words and punctuation, x1.3) so the chunker doesn't need the
embedding model; the estimate errs high, which keeps chunks under bge-small's 512-token limit.
"""

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path

from markdown_it import MarkdownIt

TARGET_TOKENS = 350
MAX_TOKENS = 480
OVERLAP_TOKENS = 50
SEPARATOR = " \u203a "  # a single right-pointing angle quotation mark


@dataclass(frozen=True)
class SourceDocument:
    slug: str
    title: str
    version: str
    synthetic: bool
    body: str  # markdown without the front matter
    sha256: str  # of the whole file


@dataclass(frozen=True)
class Chunk:
    chunk_id: str  # slug#anchor/ordinal
    slug: str
    section_path: str  # "Refund and returns policy > Right of withdrawal > Who can use it"
    anchor: str  # heading anchor on the document page
    ordinal: int  # position in the document
    text: str  # the section text (what is shown and cited)
    token_count: int

    @property
    def embedding_text(self) -> str:
        return f"{self.section_path}\n\n{self.text}"


class DocumentError(ValueError):
    """A document file is missing its front matter or a required field."""


def estimate_tokens(text: str) -> int:
    return round(len(re.findall(r"\w+|[^\w\s]", text)) * 1.3)


def anchor_for(heading: str) -> str:
    """GitHub-style heading anchor: lower case, punctuation dropped, spaces to hyphens."""
    text = re.sub(r"[^\w\s-]", "", heading.lower(), flags=re.UNICODE)
    return re.sub(r"\s+", "-", text.strip())


def load_document(path: Path) -> SourceDocument:
    raw = path.read_text(encoding="utf-8")
    match = re.match(r"^---\n(.*?)\n---\n(.*)$", raw, flags=re.DOTALL)
    if not match:
        raise DocumentError(f"{path.name}: no front matter")
    fields = dict(
        (key.strip(), value.strip().strip('"'))
        for key, value in (
            line.split(":", 1) for line in match.group(1).splitlines() if ":" in line
        )
    )
    for required in ("title", "slug", "version", "synthetic"):
        if required not in fields:
            raise DocumentError(f"{path.name}: front matter has no {required}")
    if fields["synthetic"] != "true":
        raise DocumentError(f"{path.name}: company documents must be marked synthetic: true")
    return SourceDocument(
        slug=fields["slug"],
        title=fields["title"],
        version=fields["version"],
        synthetic=True,
        body=match.group(2),
        sha256=hashlib.sha256(raw.encode()).hexdigest(),
    )


def load_documents(folder: Path) -> list[SourceDocument]:
    return [load_document(p) for p in sorted(folder.glob("*.md"))]


@dataclass
class _Section:
    path: list[str]
    anchor: str
    lines: list[str]


def _sections(doc: SourceDocument) -> list[_Section]:
    """Sections split at H1 to H3 headings, each with its heading path and own text."""
    lines = doc.body.splitlines()
    headings = [
        (t.map[0], int(t.tag[1]), lines[t.map[0]].lstrip("#").strip())
        for t in MarkdownIt().parse(doc.body)
        if t.type == "heading_open" and t.map and t.tag in ("h1", "h2", "h3")
    ]
    sections: list[_Section] = []
    trail: dict[int, str] = {}
    starts = [h[0] for h in headings] + [len(lines)]
    for (line, level, text), end in zip(headings, starts[1:], strict=True):
        trail = {lvl: name for lvl, name in trail.items() if lvl < level}
        trail[level] = text if level > 1 else doc.title
        path = [trail[lvl] for lvl in sorted(trail)]
        sections.append(_Section(path, anchor_for(text), lines[line + 1 : end]))
    return sections


def _paragraphs(lines: list[str]) -> list[str]:
    text = "\n".join(lines)
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    return [p for p in paragraphs if not p.startswith("> **Synthetic document")]


def _pack(paragraphs: list[str]) -> list[str]:
    """Group paragraphs into pieces of about TARGET_TOKENS, never over MAX_TOKENS where a single
    paragraph allows, carrying the last paragraph over when it fits in OVERLAP_TOKENS."""
    pieces: list[list[str]] = [[]]
    for paragraph in paragraphs:
        current = pieces[-1]
        size = estimate_tokens("\n\n".join([*current, paragraph]))
        if current and (
            size > MAX_TOKENS or estimate_tokens("\n\n".join(current)) >= TARGET_TOKENS
        ):
            tail = current[-1:] if estimate_tokens(current[-1]) <= OVERLAP_TOKENS else []
            pieces.append([*tail, paragraph])
        else:
            current.append(paragraph)
    return ["\n\n".join(p) for p in pieces if p]


def chunk_document(doc: SourceDocument) -> list[Chunk]:
    chunks: list[Chunk] = []
    for section in _sections(doc):
        for piece in _pack(_paragraphs(section.lines)):
            ordinal = len(chunks)
            chunks.append(
                Chunk(
                    chunk_id=f"{doc.slug}#{section.anchor}/{ordinal}",
                    slug=doc.slug,
                    section_path=SEPARATOR.join(section.path),
                    anchor=section.anchor,
                    ordinal=ordinal,
                    text=piece,
                    token_count=estimate_tokens(piece),
                )
            )
    return chunks
