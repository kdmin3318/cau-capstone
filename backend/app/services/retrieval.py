"""검색: 긴 글을 조각내 두고, 질문과 맞는 조각을 찾음 (AI 호출 없음). 11/14 동민과 정한 구조의 바탕.

왜 필요한가
- AI 팀원 묻기(#23)는 작업 본문을 앞 1,500자만 넣어서, 답이 뒷부분에 있으면 못 찾음
- 글 전체를 넣으면 길어서 느리고 비싸짐 → 질문과 관련된 조각만 골라 넣음 (RAG)

원리
- 조각(청크): 글을 줄 경계에서 약 800자씩 자르고, 앞 조각의 끝 120자를 다음 조각 앞에 겹쳐 둠
  (경계에 걸친 문장도 어느 한 조각에는 온전히 들어가게)
- 낱말 단위: 한국어는 조사 때문에 '설문을'과 '설문은'이 다른 낱말이 됨 → 낱말 안에서 두 글자씩 자른
  조각(2-gram: 설문을 → 설문, 문을)으로 비교. 영어·숫자·날짜(11/20)는 통째로 한 낱말
- 점수: BM25. 질문 낱말이 조각에 많이 나올수록 높지만,
  (1) **여러 조각에 흔한 낱말일수록 점수를 낮게 줌(IDF)** → '있어', '해서' 같은 말투가 아무 조각에나 걸리지 않음
  (2) 같은 낱말이 여러 번 나와도 점수가 끝없이 오르지 않음, 긴 조각이 유리하지 않게 길이를 보정
- 불용어: 질문 말투(뭐야, 언제, 어떻게, 있어, 했었지…)는 질문에서 아예 뺌 (동민 #2 리뷰)
- 조각마다 문서 제목을 앞에 붙여서 같이 비교 (제목에만 있는 낱말도 찾게)

한계 (실험으로 재는 중, evals/qa)
- 동의어('마감'과 '기한')는 글자가 달라서 못 찾음 → 그때는 AI가 검색 도구로 다른 낱말을 넣어 다시 찾게 하거나, 임베딩을 씀
- 질문이 아주 짧으면 낱말이 적어서 약함 → 작업 목록·팀 메모는 검색과 상관없이 항상 넣음
"""

import math
import re
from collections import Counter
from dataclasses import dataclass, field

CHUNK_SIZE = 800
CHUNK_OVERLAP = 120
BM25_K1 = 1.2
BM25_B = 0.75

# 질문 말투 (동민 #2 리뷰). 낱말 통째로 같을 때만 뺌 → '발표'처럼 뜻이 있는 낱말은 남음
STOPWORDS = frozenset(
    """
    뭐 뭐야 뭐지 뭐였지 뭐였더라 뭔데 뭘 무엇 무슨 어떤 어떻게 어땠어 어떻게돼 왜 언제 언제야 언제였지 어디 어디야 누구 누구야 누가
    몇 얼마 얼마나 있어 있어요 있나 있었지 있었나 없어 없어요 없나 해 했어 했었지 했나 했었나 하기로 할까 하자 해줘 알려줘 알려 주세요
    줘 좀 그거 그게 그건 이거 이게 저거 거 것 건 게 우리 근데 그럼 그리고 아 어 음 혹시 다시 그 이 저 요 네 예 응 ㅇㅇ
    이야 이에요 예요 인가 인가요 일까 였지 였나 였어 맞아 맞지 됐어 됐나 되나 돼 되어 하는 하던 한 할 하고 정했어 정했지 정했나
    있잖아 뭐로 거야 진짜 진짜로 결국 그냥 막 약간 그래서
    """.split()  # noqa: SIM905 (말투 목록은 띄어쓰기로 적는 게 읽기 쉬움)
)

_WORD = re.compile(r"\d{1,2}/\d{1,2}|[a-z0-9_]+|[가-힣]+", re.IGNORECASE)
_HANGUL = re.compile(r"[가-힣]+")


def _words(text: str) -> list[str]:
    return [w.lower() for w in _WORD.findall(text)]


def _terms_of_word(w: str) -> list[str]:
    if _HANGUL.fullmatch(w):
        if len(w) == 1:
            return [w]
        return [w[i : i + 2] for i in range(len(w) - 1)]
    return [w]


def doc_terms(text: str) -> list[str]:
    out: list[str] = []
    for w in _words(text):
        out.extend(_terms_of_word(w))
    return out


def query_terms(question: str) -> list[str]:
    """질문 → 검색 낱말. 말투(불용어)를 빼고, 남은 게 없으면 원래 낱말을 씀."""
    words = _words(question)
    kept = [w for w in words if w not in STOPWORDS and _strip_tail(w) not in STOPWORDS]
    out: list[str] = []
    for w in kept or words:
        out.extend(_terms_of_word(w))
    return out


def _strip_tail(w: str) -> str:
    """'언제야', '뭐였지?' 같은 말끝을 떼고 다시 불용어인지 봄."""
    return re.sub(r"(야|요|지|나|니|냐|죠|어|까)$", "", w)


@dataclass
class Doc:
    key: str  # T3 / R2 / C15 / M
    title: str
    text: str
    kind: str = ""  # 작업 / 기록 / 댓글 / 메모


@dataclass
class Chunk:
    id: str  # T3#2 (문서 T3의 2번째 조각, 1부터)
    doc: Doc
    part: int
    text: str
    terms: Counter = field(default_factory=Counter, repr=False)
    length: int = 0


def split_text(text: str, size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> list[str]:
    """줄 경계에서 size자 안팎으로 자름. 한 줄이 size보다 길면 그 줄만 글자 수로 자름. 조각끼리 overlap자 겹침."""
    text = text.strip()
    if len(text) <= size:
        return [text] if text else []
    lines: list[str] = []
    for line in text.split("\n"):
        while len(line) > size:
            lines.append(line[:size])
            line = line[size:]
        lines.append(line)
    parts: list[str] = []
    cur = ""
    for line in lines:
        if cur and len(cur) + 1 + len(line) > size:
            parts.append(cur)
            tail = cur[-overlap:] if overlap else ""
            cur = (tail + "\n" + line) if tail else line
        else:
            cur = f"{cur}\n{line}" if cur else line
    if cur.strip():
        parts.append(cur)
    return parts


class Index:
    """문서들을 조각내고 BM25로 찾는 색인. 요청마다 새로 만들어도 될 만큼 가벼움 (팀 자료 수백 조각)."""

    def __init__(self, docs: list[Doc], size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP):
        self.chunks: list[Chunk] = []
        for d in docs:
            for i, text in enumerate(split_text(d.text, size, overlap), 1):
                c = Chunk(id=f"{d.key}#{i}", doc=d, part=i, text=text)
                terms = doc_terms(f"{d.title}\n{text}")
                c.terms = Counter(terms)
                c.length = len(terms)
                self.chunks.append(c)
        self.by_id = {c.id: c for c in self.chunks}
        n = len(self.chunks) or 1
        self.avg_len = sum(c.length for c in self.chunks) / n or 1.0
        df: Counter = Counter()
        for c in self.chunks:
            df.update(c.terms.keys())
        self.idf = {t: math.log((n - f + 0.5) / (f + 0.5) + 1) for t, f in df.items()}

    def scores(self, question: str) -> dict[str, float]:
        q = set(query_terms(question))
        out: dict[str, float] = {}
        for c in self.chunks:
            s = 0.0
            for t in q:
                tf = c.terms.get(t)
                if not tf:
                    continue
                norm = BM25_K1 * (1 - BM25_B + BM25_B * c.length / self.avg_len)
                s += self.idf.get(t, 0.0) * tf * (BM25_K1 + 1) / (tf + norm)
            if s > 0:
                out[c.id] = s
        return out

    def search(self, question: str, k: int = 6) -> list[tuple[float, Chunk]]:
        ranked = sorted(self.scores(question).items(), key=lambda x: -x[1])[:k]
        return [(s, self.by_id[cid]) for cid, s in ranked]
