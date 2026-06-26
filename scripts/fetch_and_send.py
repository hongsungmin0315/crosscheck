"""2단계 동작 확인용 스크립트.

Reddit 새 글을 수집해서, 아직 안 보낸 글만 Discord 로 전송한다.
SQLite 캐시(seen_posts)로 중복 전송을 막는다.

사용법 (프로젝트 루트에서):
    .venv/bin/python scripts/fetch_and_send.py
    .venv/bin/python scripts/fetch_and_send.py worldnews technology
    .venv/bin/python scripts/fetch_and_send.py --limit 3 worldnews
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

# 프로젝트 루트를 import 경로에 추가 (core 패키지를 설치 없이 쓰기 위함).
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.cache import Cache  # noqa: E402
from core.discord import send_discord  # noqa: E402
from core.mock_data import get_mock_posts  # noqa: E402
from core.reddit import RedditPost, get_reddit_posts  # noqa: E402


def format_post(post: RedditPost) -> str:
    """글 하나를 Discord 메시지 문자열로 만든다."""
    lines = [
        f"**[r/{post.subreddit}] {post.title}**",
        f"작성자: u/{post.author} · 점수: {post.score}",
        f"<{post.permalink}>",
    ]
    # 링크 글이면 외부 링크도 같이 보여준다.
    if post.url and post.url not in post.permalink:
        lines.append(f"링크: {post.url}")
    return "\n".join(lines)


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

    parser = argparse.ArgumentParser(description="Reddit 새 글을 Discord 로 전송")
    parser.add_argument(
        "subreddits", nargs="*", default=["worldnews"],
        help="수집할 서브레딧 이름들 (기본: worldnews)",
    )
    parser.add_argument(
        "--limit", type=int, default=5, help="서브레딧당 가져올 최대 글 수 (기본: 5)"
    )
    parser.add_argument(
        "--mock", action="store_true",
        help="Reddit 키 없이 가짜 데이터로 파이프라인 검증",
    )
    args = parser.parse_args()

    with Cache() as cache:
        # 1) 수집 — 이미 처리한 글은 exclude_ids 로 제외
        try:
            if args.mock:
                print("[목업 모드] 가짜 글로 파이프라인을 검증합니다.")
                posts = get_mock_posts(exclude_ids=cache.seen_ids())
            else:
                posts = get_reddit_posts(
                    args.subreddits, limit=args.limit, exclude_ids=cache.seen_ids()
                )
        except RuntimeError as exc:
            print(f"수집 실패: {exc}", file=sys.stderr)
            return 1

        if not posts:
            print("새 글이 없습니다. (모두 이미 전송됨)")
            return 0

        print(f"새 글 {len(posts)}개 전송 시작...")

        # 2) 전송 + 처리됨 기록 (1건 실패는 건너뛰고 계속)
        sent = 0
        for post in posts:
            try:
                send_discord(format_post(post))
            except Exception as exc:  # noqa: BLE001
                print(f"전송 실패 (글 {post.id}): {exc}", file=sys.stderr)
                continue
            cache.mark_seen(post.id, post.subreddit)
            sent += 1
            print(f"  ✓ r/{post.subreddit}: {post.title[:50]}")

    print(f"완료: {sent}개 전송, Discord 채널을 확인하세요.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
