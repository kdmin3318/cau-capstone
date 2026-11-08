"""파일 올리기·내려받기·지우기 + PPT·Word·PDF 내용을 AI 판정에 쓰기."""

import io
import zipfile
from pathlib import Path

import pytest
from sqlalchemy import select, text

from app.models import LlmEvaluation
from app.services import ai_check, file_text
from tests.test_ai_check import ScriptedClient, _consent
from tests.test_tasks import _base, _create

PPTX_MIME = "application/vnd.openxmlformats-officedocument.presentationml.presentation"


def make_pptx(slides: list[tuple[str, str]], notes: str | None = None) -> bytes:
    from pptx import Presentation

    prs = Presentation()
    for i, (title, body) in enumerate(slides):
        s = prs.slides.add_slide(prs.slide_layouts[1])
        s.shapes.title.text = title
        s.placeholders[1].text = body
        if notes and i == 0:
            s.notes_slide.notes_text_frame.text = notes
    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()


def make_docx(paragraphs: list[str], table: list[list[str]] | None = None) -> bytes:
    from docx import Document

    doc = Document()
    for p in paragraphs:
        doc.add_paragraph(p)
    if table:
        t = doc.add_table(rows=len(table), cols=len(table[0]))
        for r, row in enumerate(table):
            for c, val in enumerate(row):
                t.cell(r, c).text = val
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def make_pdf(line: str) -> bytes:
    """글 한 줄이 들어 있는 가장 작은 PDF (영문)."""
    stream = f"BT /F1 12 Tf 72 720 Td ({line}) Tj ET".encode()
    objs = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = io.BytesIO()
    out.write(b"%PDF-1.4\n")
    offsets = []
    for i, body in enumerate(objs, start=1):
        offsets.append(out.tell())
        out.write(f"{i} 0 obj\n".encode() + body + b"\nendobj\n")
    xref = out.tell()
    out.write(f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode())
    for off in offsets:
        out.write(f"{off:010d} 00000 n \n".encode())
    out.write(f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF".encode())
    return out.getvalue()


PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


@pytest.fixture(autouse=True)
def _upload_dir(tmp_path, monkeypatch, settings):
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path / "uploads"))


@pytest.fixture
def task(client, project, people):
    """서연이 담당인 작업."""
    return _create(client, project, people["minjun"], assignee_ids=[people["seoyeon"].id]).json()


def _upload(client, project, task, who, name, data, mime="application/octet-stream"):
    return client.post(
        f"{_base(project)}/{task['id']}/files", files={"file": (name, data, mime)}, headers=who.headers
    )


def _detail(client, project, task, who):
    return client.get(f"{_base(project)}/{task['id']}", headers=who.headers).json()


# ---------- 올리기·내려받기·지우기 ----------

def test_upload_pptx_download_and_detail(client, project, people, task):
    data = make_pptx([("경쟁 브랜드 조사", "브랜드 A — 2~5만 원대")])
    res = _upload(client, project, task, people["seoyeon"], "브랜드 조사.pptx", data, PPTX_MIME)
    assert res.status_code == 201, res.text
    f = res.json()
    assert f["name"] == "브랜드 조사.pptx"
    assert f["size_bytes"] == len(data)
    assert f["mime_type"] == PPTX_MIME
    assert f["readable"] is True and f["read_note"] is None
    assert f["created_by"]["name"] == "서연"

    d = _detail(client, project, task, people["hyunwoo"])
    assert [x["id"] for x in d["files"]] == [f["id"]]
    assert d["links"] == []
    assert d["status"] == "DRAFTING"  # 파일도 '내용'

    # 팀원 누구나 내려받기, 한글 이름 그대로
    dl = client.get(f"{_base(project)}/{task['id']}/files/{f['id']}/download", headers=people["hyunwoo"].headers)
    assert dl.status_code == 200
    assert dl.content == data
    assert "attachment" in dl.headers["content-disposition"]
    assert "filename*=utf-8''" in dl.headers["content-disposition"].lower()
    assert dl.headers["x-content-type-options"] == "nosniff"


def test_file_alone_counts_as_content_at_deadline(client, project, people, task):
    _upload(client, project, task, people["seoyeon"], "a.pdf", make_pdf("hello"))
    res = client.post(f"{_base(project)}/{task['id']}/submit", headers=people["seoyeon"].headers)
    assert res.status_code == 200 and res.json()["status"] == "SUBMITTED"


def test_image_is_stored_but_not_readable(client, project, people, task):
    res = _upload(client, project, task, people["seoyeon"], "화이트보드.png", PNG, "image/png")
    assert res.status_code == 201
    assert res.json()["readable"] is False
    assert "아직" in res.json()["read_note"]


def test_delete_file(client, project, people, task, db, settings):
    f = _upload(client, project, task, people["seoyeon"], "a.txt", "메모".encode()).json()
    url = f"{_base(project)}/{task['id']}/files/{f['id']}"
    assert client.delete(url, headers=people["hyunwoo"].headers).status_code == 403  # 담당자 아님
    assert client.delete(url, headers=people["seoyeon"].headers).status_code == 204
    assert _detail(client, project, task, people["seoyeon"])["files"] == []
    assert client.get(url + "/download", headers=people["seoyeon"].headers).status_code == 404
    # 제출본에 들어간 적 없는 파일 → 디스크에서도 지우고 뽑은 글도 비움 (기록용 행만 남음)
    row = db.execute(text("SELECT extracted_text, storage_key FROM attachments")).one()
    assert row.extracted_text is None
    assert not (Path(settings.UPLOAD_DIR) / row.storage_key).exists()
    # 링크 지우기 API로는 파일을 못 지움
    assert client.delete(f"{_base(project)}/{task['id']}/links/{f['id']}", headers=people["seoyeon"].headers).status_code == 404


# ---------- 막는 것 ----------

def test_only_assignee_can_upload_and_outsider_cannot_download(client, project, people, task):
    assert _upload(client, project, task, people["hyunwoo"], "a.txt", b"x").status_code == 403
    f = _upload(client, project, task, people["seoyeon"], "a.txt", b"x").json()
    res = client.get(f"{_base(project)}/{task['id']}/files/{f['id']}/download", headers=people["outsider"].headers)
    assert res.status_code == 403


@pytest.mark.parametrize(
    ("name", "data", "code"),
    [
        ("virus.exe", b"MZ", "FILE_TYPE_NOT_ALLOWED"),
        ("page.html", b"<script>", "FILE_TYPE_NOT_ALLOWED"),
        ("fake.pptx", b"not a zip", "FILE_TYPE_MISMATCH"),
        ("fake.pdf", PNG, "FILE_TYPE_MISMATCH"),
        ("bin.txt", b"a\x00b", "FILE_TYPE_MISMATCH"),
        ("empty.pdf", b"", "FILE_EMPTY"),
    ],
)
def test_rejects_bad_files(client, project, people, task, name, data, code):
    res = _upload(client, project, task, people["seoyeon"], name, data)
    assert res.status_code == 400
    assert res.json()["code"] == code


def test_size_limits(client, project, people, task, monkeypatch, settings):
    monkeypatch.setattr(settings, "UPLOAD_MAX_MB", 1)
    res = _upload(client, project, task, people["seoyeon"], "big.txt", b"a" * (1024 * 1024 + 1))
    assert res.status_code == 413 and res.json()["code"] == "FILE_TOO_LARGE"

    monkeypatch.setattr(settings, "TEAM_STORAGE_MAX_MB", 1)
    assert _upload(client, project, task, people["seoyeon"], "a.txt", b"a" * 700_000).status_code == 201
    res = _upload(client, project, task, people["seoyeon"], "b.txt", b"a" * 700_000)
    assert res.status_code == 413 and res.json()["code"] == "TEAM_STORAGE_FULL"


def test_path_in_filename_is_ignored(client, project, people, task, settings):
    f = _upload(client, project, task, people["seoyeon"], "../../etc/passwd.txt", b"x").json()
    assert f["name"] == "passwd.txt"
    # 실제 파일은 업로드 폴더 안에 무작위 이름으로 저장
    from pathlib import Path

    stored = list(Path(settings.UPLOAD_DIR).rglob("*.txt"))
    assert len(stored) == 1 and "passwd" not in stored[0].name


# ---------- 글 뽑기 ----------

def test_extract_pptx_with_slide_markers_and_notes():
    data = make_pptx([("목차", "1. 문제\n2. 해결"), ("결론", "팀온을 쓰자")], notes="여기서 웃기")
    out = file_text.extract(".pptx", data)
    assert out.status == "READABLE"
    assert out.text.startswith("(슬라이드 2장)")
    assert "[슬라이드 1]\n목차" in out.text and "[슬라이드 2]\n결론" in out.text
    assert "(발표자 노트) 여기서 웃기" in out.text


def test_extract_docx_with_table():
    out = file_text.extract(".docx", make_docx(["요약 문단입니다."], [["브랜드", "가격"], ["A", "2만 원"]]))
    assert out.status == "READABLE"
    assert "요약 문단입니다." in out.text and "A | 2만 원" in out.text


def test_extract_pdf_with_page_markers():
    out = file_text.extract(".pdf", make_pdf("Brand A price 20000"))
    assert out.status == "READABLE"
    assert "[페이지 1]" in out.text and "Brand A price 20000" in out.text


def test_extract_txt_cp949_and_broken_files():
    assert file_text.extract(".txt", "한글 메모".encode("cp949")).text == "한글 메모"
    broken = file_text.extract(".pptx", b"PK\x03\x04garbage")
    assert broken.status == "FAILED" and broken.text is None
    assert file_text.extract(".png", PNG).status == "UNREADABLE"


def test_zip_bomb_is_not_parsed(monkeypatch):
    monkeypatch.setattr(file_text, "MAX_UNZIPPED_BYTES", 1000)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("ppt/big.xml", "a" * 100_000)
    assert file_text.extract(".pptx", buf.getvalue()).status == "FAILED"


def test_very_long_text_is_capped():
    out = file_text.extract(".txt", ("가" * (file_text.MAX_TEXT_CHARS + 100)).encode())
    assert len(out.text) < file_text.MAX_TEXT_CHARS + 50 and out.text.endswith("생략)")


# ---------- AI 판정에 파일 내용 쓰기 ----------

@pytest.fixture
def use_client(monkeypatch, settings):
    def _use(c):
        monkeypatch.setattr(settings, "LLM_PROVIDER", "fake")
        monkeypatch.setattr(ai_check, "get_client", lambda: c)
        return c

    return _use


def test_ppt_only_submission_is_judged_by_ai(client, project, people, use_client, db):
    """본문은 비어 있고 PPT만 올려도 AI가 PPT 내용으로 완료 조건을 확인."""
    _consent(client, people["seoyeon"])
    t = _create(
        client, project, people["minjun"], assignee_ids=[people["seoyeon"].id],
        deliverable_type="FILE", completion_criteria=["결론 슬라이드"],
    ).json()
    ai = use_client(ScriptedClient(["MET"], quotes={0: "[슬라이드 2]\n결론"}))
    _upload(client, project, t, people["seoyeon"], "발표.pptx", make_pptx([("목차", "문제"), ("결론", "팀온을 쓰자")]))

    d = _detail(client, project, t, people["seoyeon"])
    assert d["ai"]["available"] is True  # 파일만 있어도 확인 가능

    res = client.post(f"{_base(project)}/{t['id']}/submit", headers=people["seoyeon"].headers).json()
    assert res["status"] == "COMPLETED"
    assert res["ai_check"]["items"][0]["quote_verified"] is True
    sent = ai.calls[0]["user"]
    assert "[첨부 파일: 발표.pptx]" in sent and "[슬라이드 2]" in sent
    # AI가 본 내용이 판정 기록에 남음
    snap = db.scalar(select(LlmEvaluation.content_snapshot))
    assert "[첨부 파일: 발표.pptx]" in snap


def test_text_and_file_are_sent_together_and_names_redacted(client, project, people, use_client):
    _consent(client, people["seoyeon"])
    t = _create(client, project, people["minjun"], assignee_ids=[people["seoyeon"].id], completion_criteria=["요약"]).json()
    ai = use_client(ScriptedClient(["MET"]))
    client.put(f"{_base(project)}/{t['id']}/page", json={"content": "본문 요약"}, headers=people["seoyeon"].headers)
    _upload(client, project, t, people["seoyeon"], "보고서.docx", make_docx(["작성자 서연 20241119"]))
    client.post(f"{_base(project)}/{t['id']}/submit", headers=people["seoyeon"].headers)
    sent = ai.calls[0]["user"]
    assert sent.index("본문 요약") < sent.index("[첨부 파일: 보고서.docx]")
    assert "서연" not in sent and "20241119" not in sent  # 파일 속 이름·학번도 가림


def test_image_only_is_not_sent(client, project, people, use_client):
    _consent(client, people["seoyeon"])
    t = _create(
        client, project, people["minjun"], assignee_ids=[people["seoyeon"].id],
        deliverable_type="FILE", completion_criteria=["사진"],
    ).json()
    ai = use_client(ScriptedClient(["MET"]))
    _upload(client, project, t, people["seoyeon"], "a.png", PNG, "image/png")
    d = _detail(client, project, t, people["seoyeon"])
    assert d["ai"]["reason"] == "NO_TEXT"
    res = client.post(f"{_base(project)}/{t['id']}/submit", headers=people["seoyeon"].headers).json()
    assert res["status"] == "SUBMITTED" and ai.calls == []


def test_judgment_uses_files_at_submit_time(client, project, people, use_client, db):
    """제출 뒤에 파일을 지워도, 재시도 판정은 제출할 때 있던 파일 내용으로."""
    from datetime import timedelta

    from app.services.judgment import run_judgment_cycle

    _consent(client, people["seoyeon"])
    t = _create(
        client, project, people["minjun"], assignee_ids=[people["seoyeon"].id],
        deliverable_type="FILE", completion_criteria=["결론"],
    ).json()
    use_client(ScriptedClient(error="timeout"))
    f = _upload(client, project, t, people["seoyeon"], "a.pptx", make_pptx([("결론", "끝")])).json()
    client.post(f"{_base(project)}/{t['id']}/submit", headers=people["seoyeon"].headers)
    db.execute(text("UPDATE attachments SET deleted_at = now() WHERE id = :id"), {"id": f["id"]})
    db.commit()
    ai = use_client(ScriptedClient(["MET"], quotes={0: "결론"}))
    run_judgment_cycle(now=ai_check.now_utc() + timedelta(minutes=1))
    assert "[첨부 파일: a.pptx]" in ai.calls[0]["user"]



# ---------- PR #11 리뷰 반영 ----------

def test_deleting_submitted_file_keeps_it_on_disk(client, project, people, task, db, settings):
    """제출본에 들어간 파일은 지워도 디스크·뽑은 글을 남김 (재판정·제출 기록용). 팀 용량에서는 빠짐."""
    from app.services.files import team_usage_bytes

    f = _upload(client, project, task, people["seoyeon"], "a.txt", "메모".encode()).json()
    client.post(f"{_base(project)}/{task['id']}/submit", headers=people["seoyeon"].headers)
    assert client.delete(f"{_base(project)}/{task['id']}/files/{f['id']}", headers=people["seoyeon"].headers).status_code == 204
    row = db.execute(text("SELECT extracted_text, storage_key FROM attachments")).one()
    assert row.extracted_text == "메모"
    assert (Path(settings.UPLOAD_DIR) / row.storage_key).exists()
    assert team_usage_bytes(db, project["id"]) == 0


def test_files_of_deleted_task_do_not_count_toward_team_storage(client, project, people, task, monkeypatch, settings):
    monkeypatch.setattr(settings, "TEAM_STORAGE_MAX_MB", 1)
    assert _upload(client, project, task, people["seoyeon"], "a.txt", b"a" * 700_000).status_code == 201
    other = _create(client, project, people["minjun"], assignee_ids=[people["seoyeon"].id]).json()
    assert _upload(client, project, other, people["seoyeon"], "b.txt", b"a" * 700_000).status_code == 413
    # 첫 작업을 지우면 그 파일은 지울 방법이 없으니 용량에서 빠져야 함
    assert client.delete(f"{_base(project)}/{task['id']}", headers=people["minjun"].headers).status_code == 204
    assert _upload(client, project, other, people["seoyeon"], "b.txt", b"a" * 700_000).status_code == 201


def test_db_failure_does_not_leave_file_on_disk(client, project, people, task, monkeypatch, settings):
    from app.services import files

    def boom(*args, **kwargs):
        raise RuntimeError("DB 저장 실패")

    monkeypatch.setattr(files, "_save_record", boom)
    assert _upload(client, project, task, people["seoyeon"], "a.txt", b"hello").status_code == 500
    assert list(Path(settings.UPLOAD_DIR).rglob("*.txt")) == []


def test_specific_read_failure_reason_is_shown(client, project, people, task):
    res = _upload(client, project, task, people["seoyeon"], "깨짐.pptx", b"PK\x03\x04 broken")
    assert res.status_code == 201
    note = res.json()["read_note"]
    assert "읽지 못했어요" in note and "(" in note and "AI 확인에서 빠져요" in note  # 실패 이유(예외 이름)까지
    assert _detail(client, project, task, people["seoyeon"])["files"][0]["read_note"] == note


def _att(name, status, text=None):
    from app.models import Attachment

    return Attachment(kind="FILE", original_name=name, extract_status=status, extracted_text=text)


def test_unreadable_file_is_mentioned_to_ai():
    out = ai_check.compose_content("본문", [_att("poster.png", "UNREADABLE"), _att("a.hwp", "FAILED")])
    assert out == "본문\n\n[첨부 파일: poster.png, 내용 확인 불가]\n\n[첨부 파일: a.hwp, 내용 확인 불가]"
    # 읽을 글이 하나도 없으면 AI를 부르지 않음 (NO_TEXT)
    assert ai_check.compose_content("  ", [_att("poster.png", "UNREADABLE")]) == ""


def test_long_body_does_not_push_files_out():
    """본문이 길어도 첨부 파일이 통째로 빠지지 않고, 잘린 곳은 표시가 남음."""
    body = "가" * 40_000
    out = ai_check.compose_content(body, [_att("결론.pptx", "READABLE", "결론 슬라이드 " + "나" * 100), _att("b.docx", "READABLE", "다" * 20_000)])
    assert len(out) <= ai_check.MAX_INPUT_CHARS
    assert "[첨부 파일: 결론.pptx]\n결론 슬라이드 " + "나" * 100 in out  # 짧은 파일은 통째로
    assert "[첨부 파일: b.docx]" in out
    assert out.count("확인 못 함") == 2  # 긴 본문과 긴 파일에 잘림 표시
    assert "뒷부분" in ai_check.SYSTEM_PROMPT and "내용 확인 불가" in ai_check.SYSTEM_PROMPT


def test_short_content_is_unchanged_and_hash_sees_everything():
    out = ai_check.compose_content("짧은 본문", [_att("a.docx", "READABLE", "파일 글")])
    assert out == "짧은 본문\n\n[첨부 파일: a.docx]\n파일 글"
    a = "가" * 30_000 + "끝A"
    b = "가" * 30_000 + "끝B"
    assert ai_check.input_hash("m", ["c"], a) != ai_check.input_hash("m", ["c"], b)


def test_fair_caps():
    assert ai_check._fair_caps([10, 20], 100) == [10, 20]
    assert ai_check._fair_caps([10, 1000, 1000], 210) == [10, 100, 100]
    assert sum(ai_check._fair_caps([5000, 3, 7000], 1000)) == 1000
