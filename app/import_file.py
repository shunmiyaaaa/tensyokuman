"""Bounded subprocess for parsing untrusted files. No extraction to disk."""

import subprocess
import sys
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

MAX_SIZE = 5 * 1024 * 1024
MAX_LENGTH = 60000


def _docx(content: bytes) -> str:
    from defusedxml.ElementTree import fromstring

    with ZipFile(BytesIO(content)) as archive:
        entries = archive.infolist()
        if len(entries) > 500 or sum(e.file_size for e in entries) > 25 * 1024 * 1024:
            raise ValueError
        if any(e.flag_bits & 1 or e.filename.lower().endswith(".bin") for e in entries):
            raise ValueError
        xml = archive.read("word/document.xml")
        if len(xml) > MAX_SIZE:
            raise ValueError
        root = fromstring(xml, forbid_dtd=True)
        word = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
        if root.tag != word + "document":
            raise ValueError
        return "\n".join(
            "".join(t.text or "" for t in p.iter(word + "t"))
            for p in root.iter(word + "p")
        )


def _pdf(content: bytes) -> str:
    from pypdf import PdfReader

    if not content.startswith(b"%PDF-"):
        raise ValueError
    reader = PdfReader(BytesIO(content))
    if reader.is_encrypted or len(reader.pages) > 40:
        raise ValueError
    return "\n".join(page.extract_text() for page in reader.pages)


def _run_parser() -> None:
    import resource

    size = 512 * 1024 * 1024
    resource.setrlimit(resource.RLIMIT_AS, (size, size))
    resource.setrlimit(resource.RLIMIT_CPU, (5, 5))
    data = sys.stdin.buffer.read(MAX_SIZE + 1)
    parser = {".docx": _docx, ".pdf": _pdf}[sys.argv[1]]
    text = parser(data)
    if len(text) > MAX_LENGTH:
        raise ValueError
    sys.stdout.buffer.write(text.encode("utf-8"))


def extract_file(filename: str, content: bytes) -> str:
    if not 0 < len(content) <= MAX_SIZE:
        raise ValueError("ファイルは空でない5MB以下のものを選んでください。")
    ext = Path(filename).suffix.lower()
    try:
        if ext in (".docx", ".pdf"):
            result = subprocess.run(
                [sys.executable, "-I", "-B", str(Path(__file__).resolve()), ext],
                input=content,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                env={},
                timeout=8,
                check=True,
            )
            text = result.stdout.decode("utf-8")
        elif ext == ".txt":
            text = content.decode("utf-8-sig")
        else:
            raise ValueError
        if not text.strip() or len(text) > MAX_LENGTH or "\x00" in text:
            raise ValueError
        return text.strip()
    except (ValueError, subprocess.SubprocessError, OSError):
        raise ValueError(
            "PDF・Word（.docx）・UTF-8テキストを使用してください。画像・暗号化文書・6万字超は非対応です。"
        ) from None


if __name__ == "__main__":
    _run_parser()
