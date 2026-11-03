"""올린 파일에서 글을 뽑아냅니다. AI가 PPT·Word·PDF도 글처럼 읽고 완료 조건을 확인하게 하려고.

단계 (10/31 회의, 동민 제안): 1단계 PPT·Word·PDF·텍스트 → 2단계 코드 → 3단계 사진.
지금은 1단계. 그 밖의 형식은 저장만 하고 "아직 못 읽는 형식"으로 둡니다.

뽑은 글에는 위치 표시를 붙입니다: [슬라이드 3], [페이지 2]. AI가 근거를 인용할 때 어디서 찾았는지 알 수 있게.
"""

import io
import zipfile
from dataclasses import dataclass

MAX_TEXT_CHARS = 50_000
# 압축을 풀었을 때 너무 큰 파일(압축 폭탄)은 읽지 않음
MAX_UNZIPPED_BYTES = 200 * 1024 * 1024
MAX_ZIP_ENTRIES = 5_000
MAX_PDF_PAGES = 300

READABLE_EXTS = {".pptx", ".docx", ".pdf", ".txt", ".md"}


@dataclass
class Extracted:
    status: str  # READABLE / UNREADABLE / FAILED
    text: str | None = None
    note: str | None = None  # 실패·못 읽는 이유 (화면 표시용)


def _cap(text: str) -> str:
    text = text.replace("\x00", "").strip()
    if len(text) > MAX_TEXT_CHARS:
        text = text[:MAX_TEXT_CHARS] + "\n…(너무 길어서 뒷부분은 생략)"
    return text


def _check_zip(data: bytes) -> None:
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        infos = z.infolist()
        if len(infos) > MAX_ZIP_ENTRIES or sum(i.file_size for i in infos) > MAX_UNZIPPED_BYTES:
            raise ValueError("압축을 풀면 너무 커요")


def _pptx(data: bytes) -> str:
    from pptx import Presentation

    _check_zip(data)
    prs = Presentation(io.BytesIO(data))
    out = []
    for n, slide in enumerate(prs.slides, start=1):
        lines = []
        for shape in slide.shapes:
            if shape.has_text_frame:
                t = shape.text_frame.text.strip()
                if t:
                    lines.append(t)
            if getattr(shape, "has_table", False) and shape.has_table:
                for row in shape.table.rows:
                    cells = [c.text.strip() for c in row.cells]
                    if any(cells):
                        lines.append(" | ".join(cells))
        if slide.has_notes_slide:
            notes = slide.notes_slide.notes_text_frame.text.strip()
            if notes:
                lines.append(f"(발표자 노트) {notes}")
        out.append(f"[슬라이드 {n}]\n" + ("\n".join(lines) if lines else "(글 없음)"))
    return f"(슬라이드 {len(prs.slides)}장)\n\n" + "\n\n".join(out)


def _docx(data: bytes) -> str:
    from docx import Document

    _check_zip(data)
    doc = Document(io.BytesIO(data))
    lines = [p.text for p in doc.paragraphs if p.text.strip()]
    for t in doc.tables:
        for row in t.rows:
            cells = [c.text.strip() for c in row.cells]
            if any(cells):
                lines.append(" | ".join(cells))
    return "\n".join(lines)


def _pdf(data: bytes) -> str:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(data))
    pages = reader.pages[:MAX_PDF_PAGES]
    out = []
    for n, page in enumerate(pages, start=1):
        out.append(f"[페이지 {n}]\n{(page.extract_text() or '').strip() or '(글 없음)'}")
    return f"(페이지 {len(reader.pages)}쪽)\n\n" + "\n\n".join(out)


def _plain(data: bytes) -> str:
    for enc in ("utf-8-sig", "cp949"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    raise ValueError("글자 인코딩을 알 수 없어요")


_READERS = {".pptx": _pptx, ".docx": _docx, ".pdf": _pdf, ".txt": _plain, ".md": _plain}


def extract(ext: str, data: bytes) -> Extracted:
    reader = _READERS.get(ext)
    if reader is None:
        return Extracted("UNREADABLE", note="이 형식은 아직 AI가 내용을 읽지 못해요.")
    try:
        text = _cap(reader(data))
    except Exception as e:  # 깨진 파일, 암호 걸린 PDF 등
        return Extracted("FAILED", note=f"파일 내용을 읽지 못했어요. ({type(e).__name__})")
    if not text.strip():
        return Extracted("FAILED", note="파일에서 글을 찾지 못했어요. (그림으로만 된 PDF 등)")
    return Extracted("READABLE", text=text)
