"""4-3단계 동작 확인용 스크립트 (검색 → 판정 체인).

주장을 넣으면 뉴스를 검색하고, 그 근거로 교차검증 판정을 출력한다.

사용법 (프로젝트 루트에서):
    .venv/bin/python scripts/test_assess.py
    .venv/bin/python scripts/test_assess.py "검증할 주장 한 문장"
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.assess import assess_claim  # noqa: E402
from core.news import search_news  # noqa: E402

_SAMPLE = "엔비디아가 차세대 AI 칩 블랙웰을 미국에서 생산하기 시작했다."

_LABEL = {
    "corroborated": "✅ 확인됨",
    "contradicted": "❌ 반박됨",
    "uncovered": "⚪ 미보도",
    "insufficient": "🟡 불충분",
}


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    claim = sys.argv[1] if len(sys.argv) > 1 else _SAMPLE

    print(f"=== 주장 ===\n{claim}\n")

    try:
        results = search_news(claim)
        assessment = assess_claim(claim, results)
    except Exception as exc:  # noqa: BLE001
        print(f"실패: {exc}", file=sys.stderr)
        return 1

    print(f"\n=== 교차검증 결과 ===")
    print(f"판정: {_LABEL.get(assessment.verdict, assessment.verdict)} (확신도 {assessment.confidence})")
    print(f"근거: {assessment.reasoning}")
    if assessment.source_idxs:
        print("근거 기사:")
        for idx in assessment.source_idxs:
            r = results[idx - 1]
            print(f"  - {r.title} ({r.source})\n    {r.url}")
    print("\n※ 이건 사실 판정이 아니라 교차검증 참고 정보입니다. 최종 판단은 사용자가 합니다.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
