"""4-2단계 동작 확인용 스크립트.

주장을 넣으면 신뢰 소스 뉴스에서 근거 후보를 검색해 출력한다.

사용법 (프로젝트 루트에서):
    .venv/bin/python scripts/test_news.py
    .venv/bin/python scripts/test_news.py "검증할 주장 한 문장"
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.news import search_news  # noqa: E402

_SAMPLE = "엔비디아가 차세대 AI 칩 생산을 시작했다."


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    claim = sys.argv[1] if len(sys.argv) > 1 else _SAMPLE

    print(f"=== 검증할 주장 ===\n{claim}\n")
    try:
        results = search_news(claim)
    except Exception as exc:  # noqa: BLE001
        print(f"검색 실패: {exc}", file=sys.stderr)
        return 1

    if not results:
        print("관련 기사를 찾지 못했습니다.")
        return 0

    print(f"=== 근거 후보 {len(results)}건 ===")
    for i, r in enumerate(results, 1):
        badge = "🟢신뢰" if r.trusted else "⚪일반"
        print(f"\n{i}. [{badge}] {r.title}  ({r.source})")
        print(f"   {r.url}")
        print(f"   요약: {r.snippet}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
