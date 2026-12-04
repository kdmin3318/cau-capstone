"""평가를 한 번에 (11/27 동민: 점수가 안정될 때까지 여러 번 돌려 보기).

    python -m evals.run_all                 # 판정·기억·채팅 답변을 한 번씩 → 성적표 표
    python -m evals.run_all --times 3       # 세 번씩 (기능마다 '안정'인지 판단하려면 3번 이상)
    python -m evals.run_all --only judge    # 이것만 (judge, memory, qa, criteria, split, plan, revise, output 중 쉼표로)

평가마다 결과는 성적표(evals/scoreboard.jsonl)에 한 줄씩 쌓이고, 마지막에 표를 다시 만듦.
실패가 20% 넘은 평가는 각 스크립트가 알아서 성적표에 안 남김.
한도(분당 요청 수)를 넘지 않게 평가 사이에 --pause초 쉼.
"""

import argparse
import subprocess
import sys
import time
from pathlib import Path

LOG = Path(__file__).resolve().parent / "scoreboard.jsonl"
STOP_AFTER = 2  # 성적표에 못 남긴 평가가 연달아 이만큼이면 멈춤 (11/28: 하루 한도에 걸려 밤새 429만 남)


def _rows() -> int:
    return len(LOG.read_text(encoding="utf-8").splitlines()) if LOG.exists() else 0


EVALS = {
    "judge": ("마감 판정", ["evals.run_eval"]),
    "memory": ("기억 반영 + 채팅 중 기억·조언", ["evals.memory.run_memory"]),
    "qa": ("채팅 답변", ["evals.qa.run_qa", "--methods", "S", "--delay", "8"]),  # 12/4: 서비스 프롬프트 그대로 (전엔 B)
    "criteria": ("완료 조건 추천·점검", ["evals.criteria.run_criteria"]),
    "split": ("작업 쪼개기", ["evals.split.run_split"]),
    "plan": ("첫 계획 초안", ["evals.plan.run_plan"]),
    "revise": ("계획 수정", ["evals.revise.run_revise"]),
    "output": ("결과물 (보고서·PPT)", ["evals.output.run_output"]),
}


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--times", type=int, default=1, help="몇 번씩 돌릴지 (3 추천)")
    p.add_argument("--only", default="", help="judge, memory, qa, criteria, split, plan, revise, output 중 쉼표로")
    p.add_argument("--pause", type=float, default=30.0, help="평가 사이 쉬는 초")
    a = p.parse_args(argv)
    names = [x.strip() for x in a.only.split(",") if x.strip()] or list(EVALS)
    bad = [x for x in names if x not in EVALS]
    if bad:
        p.error(f"모르는 평가: {', '.join(bad)} (judge, memory, qa, criteria, split, plan, revise, output 중에서)")

    failed, skipped, streak, stopped = [], [], 0, False
    total = a.times * len(names)
    step = 0
    for t in range(1, a.times + 1):
        for name in names:
            step += 1
            title, cmd = EVALS[name]
            print(f"\n===== [{step}/{total}] {title} ({t}번째) =====", flush=True)
            before = _rows()
            code = subprocess.call([sys.executable, "-m", *cmd])
            if code != 0:
                failed.append(f"{title} {t}번째")
            # 실패가 많아 성적표에 안 남은 평가 (호출 실패 20% 넘음)
            if _rows() == before:
                skipped.append(f"{title} {t}번째")
                streak += 1
            else:
                streak = 0
            if streak >= STOP_AFTER:
                stopped = True
                break
            if step < total and a.pause:
                time.sleep(a.pause)
        if stopped:
            break

    print("\n===== 성적표 =====", flush=True)
    subprocess.call([sys.executable, "-m", "evals.scoreboard"])
    if skipped:
        print("\n성적표에 못 남긴 평가 (호출 실패가 많음): " + ", ".join(skipped))
    if stopped:
        print(f"평가 {STOP_AFTER}개가 연달아 실패해서 멈췄어요. 대부분 HTTP 429면 하루 사용 한도에 걸린 거예요."
              " 한도는 한국 시간 오후 5시쯤 풀리니 그 뒤에 다시 돌려 주세요.")
    if failed:
        print("\n중간에 멈춘 평가: " + ", ".join(failed) + " (위 에러를 보내 주세요)")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
