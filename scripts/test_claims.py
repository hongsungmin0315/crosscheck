"""4-1단계 동작 확인용 스크립트.

글 본문을 넣으면 검증 가능한 주장을 추출해 출력한다.

사용법 (프로젝트 루트에서):
    .venv/bin/python scripts/test_claims.py
    .venv/bin/python scripts/test_claims.py "검증할 글 내용..."
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.claims import extract_claims  # noqa: E402

# 기본 예시: 검증 가능한 주장 + 의견이 섞인 글
_SAMPLE = (
    "엔비디아가 차세대 AI 칩 양산을 시작했다는 소식이다. "
    "애플도 인도 생산 비중을 25%까지 늘릴 계획이라고 한다. "
    "개인적으로는 이번 분기 실적이 기대된다. 다들 어떻게 생각해?"
)


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    text = sys.argv[1] if len(sys.argv) > 1 else _SAMPLE

    print(f"=== 입력 글 ===\n{text}\n")
    try:
        claims = extract_claims(text)
    except Exception as exc:  # noqa: BLE001
        print(f"추출 실패: {exc}", file=sys.stderr)
        return 1

    if not claims:
        print("검증 가능한 주장이 없습니다.")
        return 0

    print(f"=== 추출된 주장 {len(claims)}개 ===")
    for i, c in enumerate(claims, 1):
        tickers = f" {c.tickers}" if c.tickers else ""
        print(f"{i}. {c.claim}{tickers}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
