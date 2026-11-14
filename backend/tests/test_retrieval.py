"""검색 모듈(services/retrieval.py)과 검색 실험 도구(evals/qa)."""

import itertools

from app.services import retrieval as rt
from evals.qa import run_qa


def test_split_text_keeps_size_and_overlap():
    text = "\n".join(f"{i}번째 줄입니다. 내용이 조금 있어요." for i in range(100))
    parts = rt.split_text(text, size=300, overlap=60)
    assert len(parts) > 5 and all(len(p) <= 300 + 60 + 1 for p in parts)
    for a, b in itertools.pairwise(parts):
        assert a[-60:] in b  # 경계에 걸친 문장도 한 조각에는 온전히 들어감
    assert rt.split_text("짧은 글") == ["짧은 글"] and rt.split_text("  ") == []
    one_long = "가" * 1000
    assert [len(p) for p in rt.split_text(one_long, size=400, overlap=0)] == [400, 400, 200]


def test_terms_bigrams_and_stopwords():
    assert rt.doc_terms("설문을 정리") == ["설문", "문을", "정리"]
    assert rt.doc_terms("API 11/20 trade_reviews") == ["api", "11/20", "trade_reviews"]
    # 말투는 빠지고 뜻 있는 낱말만 남음 (동민 #2)
    assert rt.query_terms("아 근데 그거 있잖아 로고 색 뭐로 했었지?") == ["로고", "색"]
    assert rt.query_terms("발표 언제야?") == ["발표"]
    # 전부 말투면 원래 낱말을 씀 (빈 검색 방지)
    assert rt.query_terms("뭐야?") == ["뭐야"]


def test_bm25_ranks_rare_words_over_common_ones():
    docs = [rt.Doc("T1", "회의", "오늘 회의 있어 있어 있어 다들 와"),
            rt.Doc("T2", "디자인", "로고 색은 초록으로 하기로 했어"),
            rt.Doc("T3", "잡담", "점심 뭐 먹었어 있어 있어")]
    idx = rt.Index(docs)
    assert idx.search("로고 색 뭐였지", 1)[0][1].id == "T2#1"
    # '있어'처럼 여러 조각에 흔한 낱말은 IDF가 낮음
    assert idx.idf["있어"] < idx.idf["로고"]
    assert idx.search("없는 낱말", 3) == []


def test_title_is_searchable_and_long_doc_tail_found():
    body = "앞부분 잡담입니다.\n" * 200 + "결론: 거래 후기는 2차 범위로 미룸"
    idx = rt.Index([rt.Doc("T5", "DB 설계", body), rt.Doc("T6", "API 명세", "엔드포인트 목록")])
    top = idx.search("거래 후기 어떻게 했어", 2)
    assert top[0][1].doc.key == "T5" and "2차" in top[0][1].text
    assert idx.search("API", 1)[0][1].doc.key == "T6"  # 제목에만 있는 낱말


def test_qa_dataset_is_well_formed():
    corpus, questions = run_qa.load()
    docs = {d.key: d.text for d in run_qa.build_docs(corpus)}
    listing = run_qa.context_base(corpus, rt.Index(run_qa.build_docs(corpus)))
    ids = [q["id"] for q in questions]
    assert len(ids) == len(set(ids)) >= 30
    for q in questions:
        assert q["category"] in {"tail", "synonym", "chatty", "short", "list", "multi", "unknown"}, q["id"]
        if q.get("unknown"):
            assert not q["evidence"]
            continue
        assert q["facts"] and q["evidence"], q["id"]
        for group in q["evidence"]:
            for e in group:
                text = listing if e["doc"] == "LIST" else docs[e["doc"]]
                assert e["text"] in text, (q["id"], e)
    # 'tail' 질문은 정말 1,500자 뒤에 근거가 있음 (지금 방식이 못 보는 곳)
    for q in questions:
        if q["category"] == "tail":
            assert any(docs[e["doc"]].find(e["text"]) >= run_qa.PAGE_EXCERPT for g in q["evidence"] for e in g), q["id"]


def test_grading():
    q = {"evidence": [[{"doc": "T1", "text": "교내 거점"}]], "facts": [["학생회관", "교내"], ["2차"]]}
    assert run_qa.is_correct(q, "교내 거점에서 만나고 후기는 2차예요")
    assert not run_qa.is_correct(q, "학생회관에서 만나요")
    assert run_qa.evidence_found(q, "…교내  거점…") is True
    unknown = {"evidence": [], "unknown": True}
    assert run_qa.is_correct(unknown, "자료에서 찾지 못했어요") and not run_qa.is_correct(unknown, "50만 원이에요")
    assert run_qa.evidence_found(unknown, "x") is None


def test_runner_end_to_end_with_fake(capsys):
    assert run_qa.main(["--provider", "fake", "--only", "q01,q19,q33", "--no-log"]) == 0
    out = capsys.readouterr().out
    assert "A 지금 방식" in out and "D B + 임베딩" in out and "유형별 정확도" in out
    assert run_qa.main(["--retrieval-only", "--methods", "A,B"]) == 0
    out = capsys.readouterr().out
    assert "놓침" in out
