"""Extraction du texte et des métadonnées (F2)."""
import csv
import io
import re
from dataclasses import dataclass, field
from datetime import datetime

SUPPORTED_TYPES = {"pdf", "docx", "txt", "html", "htm", "md", "markdown", "csv"}


@dataclass
class Extracted:
    text: str
    title: str | None = None
    author: str | None = None
    created: datetime | None = None
    meta: dict = field(default_factory=dict)


def normalize_type(filename: str) -> str:
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    return {"htm": "html", "markdown": "md"}.get(ext, ext)


def clean_text(text: str) -> str:
    text = text.replace("\x00", " ")
    text = re.sub(r"-\n(\w)", r"\1", text)  # césures de fin de ligne
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n\n", text)
    return text.strip()


def _pdf_date(value: str | None) -> datetime | None:
    if not value:
        return None
    m = re.match(r"D:(\d{4})(\d{2})(\d{2})", value)
    return datetime(int(m[1]), int(m[2]), int(m[3])) if m else None


def _extract_pdf(data: bytes) -> Extracted:
    import pymupdf

    with pymupdf.open(stream=data, filetype="pdf") as doc:
        text = "\n\n".join(page.get_text() for page in doc)
        meta = doc.metadata or {}
    return Extracted(
        text=text,
        title=meta.get("title") or None,
        author=meta.get("author") or None,
        created=_pdf_date(meta.get("creationDate")),
        meta={"pages": len(text) and text.count("\f") + 1},
    )


def _extract_docx(data: bytes) -> Extracted:
    import docx

    d = docx.Document(io.BytesIO(data))
    parts = [p.text for p in d.paragraphs]
    for table in d.tables:
        for row in table.rows:
            parts.append(" | ".join(c.text for c in row.cells))
    cp = d.core_properties
    return Extracted(text="\n".join(parts), title=cp.title or None, author=cp.author or None, created=cp.created)


_BLOCK_TAGS = ["p", "div", "li", "br", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "section", "article",
               "blockquote", "pre", "td", "th"]


def _extract_html(data: bytes) -> Extracted:
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(data, "html.parser")
    for tag in soup(["script", "style", "noscript", "nav", "footer"]):
        tag.decompose()
    title = soup.title.string.strip() if soup.title and soup.title.string else None
    if soup.title:
        soup.title.decompose()
    author_tag = soup.find("meta", attrs={"name": "author"})
    # sauts de ligne après les éléments de bloc uniquement (pas autour de <strong>, <a>…)
    for tag in soup.find_all(_BLOCK_TAGS):
        tag.append("\n\n" if tag.name in ("p", "h1", "h2", "h3", "h4", "h5", "h6", "div", "section") else "\n")
    return Extracted(
        text=soup.get_text(),
        title=title,
        author=author_tag.get("content") if author_tag else None,
    )


def _extract_md(data: bytes) -> Extracted:
    import markdown

    raw = data.decode("utf-8", errors="replace")
    h1 = re.search(r"^#\s+(.+)$", raw, re.MULTILINE)
    html = markdown.markdown(raw)
    ex = _extract_html(html.encode())
    ex.title = h1.group(1).strip() if h1 else None
    return ex


def _extract_csv(data: bytes) -> Extracted:
    raw = data.decode("utf-8", errors="replace")
    try:
        dialect = csv.Sniffer().sniff(raw[:4096])
    except csv.Error:
        dialect = csv.excel
    rows = list(csv.reader(io.StringIO(raw), dialect))
    if not rows:
        return Extracted(text="")
    header, body = rows[0], rows[1:]
    lines = ["; ".join(f"{h}: {v}" for h, v in zip(header, r) if v) for r in body]
    return Extracted(text="\n".join(lines), meta={"rows": len(body)})


def extract(data: bytes, file_type: str) -> Extracted:
    ft = normalize_type("x." + file_type)
    if ft == "pdf":
        ex = _extract_pdf(data)
    elif ft == "docx":
        ex = _extract_docx(data)
    elif ft == "html":
        ex = _extract_html(data)
    elif ft == "md":
        ex = _extract_md(data)
    elif ft == "csv":
        ex = _extract_csv(data)
    elif ft == "txt":
        ex = Extracted(text=data.decode("utf-8", errors="replace"))
    else:
        raise ValueError(f"Type de fichier non supporté : {file_type}")
    ex.text = clean_text(ex.text)
    return ex


# Signatures binaires attendues (validation stricte des fichiers envoyés)
_MAGIC = {"pdf": b"%PDF", "docx": b"PK\x03\x04"}


def validate_content(data: bytes, file_type: str) -> None:
    magic = _MAGIC.get(file_type)
    if magic and not data.startswith(magic):
        raise ValueError("Le contenu ne correspond pas au type de fichier déclaré")
    if file_type not in _MAGIC and b"\x00" in data[:4096]:
        raise ValueError("Fichier texte invalide (contenu binaire)")
