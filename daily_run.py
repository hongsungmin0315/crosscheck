"""매일 아침 1회 실행하는 자동 진입점 (5단계, CLAUDE.md 방식 A: 결정적 파이프라인).

흐름:
  안 본 글 수집 → 글마다 교차검증(crosscheck_post) → 다이제스트 → Discord 전송 → 캐시 기록

cron/launchd가 이 파일을 호출한다. core 함수를 정해진 순서로 부르기만 한다(로직 중복 X).

사용법 (프로젝트 루트에서):
    .venv/bin/python daily_run.py --mock          # 목업 글로 1회 실행
    .venv/bin/python daily_run.py                 # 진짜 Reddit (키 필요)
    .venv/bin/python daily_run.py --dry-run       # Discord 전송 없이 콘솔만
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from core.cache import Cache  # noqa: E402
from core.discord import send_discord  # noqa: E402
from core.mock_data import get_mock_posts  # noqa: E402
from core.pipeline import crosscheck_post, format_digest_message  # noqa: E402
from core.reddit_rss import get_reddit_posts_rss  # noqa: E402

logger = logging.getLogger("daily_run")

# 모니터링할 서브레딧 (미국 주식 중심).
SUBREDDITS = ["stocks", "StockMarket", "SecurityAnalysis", "investing"]

# 서브레딧별 가져올 글 수 (API 비용 절감). 여기 없는 서브레딧은 1개.
# stocks 2개 + 나머지 3개 × 1개 = 총 5개.
PER_SUB_LIMITS = {"stocks": 2}


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    parser = argparse.ArgumentParser(description="crosscheck 일일 자동 실행")
    parser.add_argument("--mock", action="store_true", help="Reddit 키 없이 목업 글로 실행")
    parser.add_argument("--dry-run", action="store_true", help="Discord 전송 없이 콘솔 출력만")
    parser.add_argument("--max-posts", type=int, default=5, help="이번 실행에서 검증할 최대 글 수(비용 관리, 기본 5)")
    parser.add_argument("--max-claims", type=int, default=3, help="글당 검증할 최대 주장 수(기본 3)")
    args = parser.parse_args()

    with Cache() as cache:
        # 1) 안 본 글 수집
        try:
            if args.mock:
                logger.info("[목업 모드] 가짜 글로 실행")
                posts = get_mock_posts(exclude_ids=cache.seen_ids())
            else:
                # RSS 공개 피드로 수집 (API 키 불필요)
                # 서브레딧별 개수: stocks 2개, 나머지 1개씩 → 총 5개
                posts = get_reddit_posts_rss(
                    SUBREDDITS, limit=PER_SUB_LIMITS, exclude_ids=cache.seen_ids()
                )
        except RuntimeError as exc:
            logger.error("글 수집 실패: %s", exc)
            return 1

        if not posts:
            logger.info("새 글이 없습니다. 종료.")
            return 0

        # 비용 관리: 이번 실행에서 검증할 글 수 상한
        posts = posts[: args.max_posts]
        logger.info("검증 대상 글 %d건", len(posts))

        sent = 0
        for post in posts:
            # 2) 교차검증 — 글 1건 실패(LLM/네트워크)가 전체 실행을 죽이지 않게 격리
            try:
                digest = crosscheck_post(post, max_claims=args.max_claims)
            except Exception as exc:  # noqa: BLE001
                logger.warning("교차검증 실패(글 %s): %s — 건너뜀", post.id, exc)
                continue  # 캐시에 기록 안 함 → 다음 실행에 재시도

            # 검증 가능한 주장이 없으면 알림은 보내지 않되, 재처리 막으려 캐시에는 기록
            if not digest.items:
                cache.mark_seen(post.id, post.subreddit)
                continue

            # 3) 다이제스트 전송
            message = format_digest_message(digest)
            if args.dry_run:
                print(f"\n{'=' * 60}\n{message}")
            else:
                try:
                    send_discord(message)
                except Exception as exc:  # noqa: BLE001 - 1건 실패가 전체를 죽이지 않게
                    logger.warning("Discord 전송 실패(글 %s): %s", post.id, exc)
                    continue  # 캐시에 기록 안 함 → 다음 실행에 재시도

            # 4) 처리됨 기록
            cache.mark_seen(post.id, post.subreddit)
            sent += 1

    logger.info("완료: 다이제스트 %d건 전송", sent)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
