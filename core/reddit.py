"""Reddit 새 글 수집 모듈 (PRAW 사용, 읽기 전용).

CLAUDE.md 2단계: get_reddit_posts 로 새 글을 가져온다.
읽기 전용(public read)이므로 사용자 로그인 없이 client_id/secret/user_agent 만으로 동작한다.
seen_posts 에 있는 글은 반환하지 않도록 exclude_ids 로 걸러낸다.
"""

from __future__ import annotations

import logging
from collections.abc import Iterable
from dataclasses import dataclass

import praw

from .config import get_optional, get_required

logger = logging.getLogger(__name__)


@dataclass
class RedditPost:
    """수집한 글 하나를 표현하는 데이터 구조."""

    id: str           # Reddit 글 고유 id (중복 방지 캐시 키로 사용)
    subreddit: str    # 어느 서브레딧에서 왔는지
    title: str        # 제목
    author: str       # 작성자 (삭제된 계정이면 "[deleted]")
    selftext: str     # 본문 (링크 글이면 빈 문자열일 수 있음)
    url: str          # 글이 가리키는 URL (링크 글의 경우 외부 링크)
    permalink: str    # 글 자체의 Reddit 주소
    created_utc: float  # 작성 시각 (UTC epoch 초)
    score: int        # 추천 점수 (4단계 저품질 글 필터링에 사용 예정)


def _make_reddit() -> praw.Reddit:
    """PRAW 클라이언트를 .env 값으로 생성한다 (읽기 전용)."""
    return praw.Reddit(
        client_id=get_required("REDDIT_CLIENT_ID"),
        client_secret=get_required("REDDIT_CLIENT_SECRET"),
        user_agent=get_optional("REDDIT_USER_AGENT", "crosscheck/0.1"),
        check_for_updates=False,
    )


def get_reddit_posts(
    subreddits: list[str],
    *,
    limit: int = 10,
    since: float | None = None,
    exclude_ids: Iterable[str] | None = None,
) -> list[RedditPost]:
    """주어진 서브레딧들에서 최신 글을 가져온다.

    Args:
        subreddits: 서브레딧 이름 리스트 (예: ["worldnews", "technology"]).
        limit: 서브레딧당 가져올 최대 글 수.
        since: 이 UTC epoch 초 이후에 작성된 글만 반환 (None이면 전부).
        exclude_ids: 이미 처리한 글 id 집합. 여기에 든 글은 제외한다.

    Returns:
        RedditPost 리스트. 작성 시각 내림차순(최신 먼저).

    Raises:
        RuntimeError: 인증/네트워크 등 수집 실패 시.
    """
    if not subreddits:
        return []

    exclude = set(exclude_ids or [])
    reddit = _make_reddit()
    posts: list[RedditPost] = []

    try:
        for name in subreddits:
            count = 0
            for submission in reddit.subreddit(name).new(limit=limit):
                if since is not None and submission.created_utc <= since:
                    continue
                if submission.id in exclude:
                    continue
                posts.append(
                    RedditPost(
                        id=submission.id,
                        subreddit=str(submission.subreddit),
                        title=submission.title or "",
                        author=str(submission.author) if submission.author else "[deleted]",
                        selftext=submission.selftext or "",
                        url=submission.url or "",
                        permalink=f"https://www.reddit.com{submission.permalink}",
                        created_utc=float(submission.created_utc),
                        score=int(submission.score),
                    )
                )
                count += 1
            logger.info("r/%s 에서 새 글 %d개 수집", name, count)
    except Exception as exc:  # noqa: BLE001 - PRAW 예외를 통일된 메시지로 감싼다.
        raise RuntimeError(f"Reddit 글 수집 실패: {exc}") from exc

    posts.sort(key=lambda p: p.created_utc, reverse=True)
    return posts
