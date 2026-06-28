"""4-4단계 동작 확인용 스크립트 (전체 체인).

글(목업 또는 Reddit) → 주장추출 → 뉴스검색 → 판정 → 다이제스트 → (선택)Discord 전송.

사용법 (프로젝트 루트에서):
    .venv/bin/python scripts/test_pipeline.py            # 목업 글 1건, 콘솔 출력만
    .venv/bin/python scripts/test_pipeline.py --send     # 결과를 Discord로도 전송
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.discord import send_discord  # noqa: E402
from core.mock_data import get_mock_posts  # noqa: E402
from core.pipeline import crosscheck_post, format_digest_message  # noqa: E402


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    parser = argparse.ArgumentParser(description="교차검증 전체 체인 테스트")
    parser.add_argument("--send", action="store_true", help="결과를 Discord 로도 전송")
    parser.add_argument("--limit", type=int, default=1, help="검증할 목업 글 수 (기본 1)")
    args = parser.parse_args()

    posts = get_mock_posts()[: args.limit]
    for post in posts:
        print(f"\n{'=' * 60}\n글: [r/{post.subreddit}] {post.title}\n{'=' * 60}")
        digest = crosscheck_post(post)
        message = format_digest_message(digest)
        print(message)
        if args.send:
            try:
                send_discord(message)
                print("\n(→ Discord 전송 완료)")
            except Exception as exc:  # noqa: BLE001
                print(f"\n(Discord 전송 실패: {exc})", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
