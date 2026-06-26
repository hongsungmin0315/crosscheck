"""Reddit API 키가 없을 때 파이프라인을 검증하기 위한 가짜(목업) 글 소스.

CLAUDE.md "소스 계층 추상화" 원칙에 따라, 진짜 get_reddit_posts 와 동일한
RedditPost 리스트를 돌려준다. 나중에 Reddit 키가 준비되면 이 모듈은 안 써도 된다.
"""

from __future__ import annotations

from .reddit import RedditPost

# 작성 시각은 고정값(예시). id 도 고정이라 재실행 시 중복 제거 동작을 확인할 수 있다.
_MOCK_POSTS: list[RedditPost] = [
    RedditPost(
        id="mock_001",
        subreddit="stocks",
        title="Nvidia, 차세대 AI 칩 양산 시작했다는 소식",
        author="example_user1",
        selftext="업계 소식통에 따르면 엔비디아가 차세대 칩 양산에 들어갔다고 한다.",
        url="https://example.com/nvidia-next-gen",
        permalink="https://www.reddit.com/r/stocks/comments/mock_001/",
        created_utc=1750900000.0,
        score=1284,
    ),
    RedditPost(
        id="mock_002",
        subreddit="investing",
        title="연준이 다음 회의에서 금리를 동결할 것이라는 전망",
        author="example_user2",
        selftext="여러 애널리스트가 이번 FOMC에서 금리 동결을 예상하고 있다.",
        url="https://www.reddit.com/r/investing/comments/mock_002/",
        permalink="https://www.reddit.com/r/investing/comments/mock_002/",
        created_utc=1750890000.0,
        score=642,
    ),
    RedditPost(
        id="mock_003",
        subreddit="stocks",
        title="애플, 인도 생산 비중을 25%까지 늘릴 계획이라는 보도",
        author="example_user3",
        selftext="공급망 다변화의 일환으로 인도 생산을 대폭 확대한다는 내용.",
        url="https://example.com/apple-india",
        permalink="https://www.reddit.com/r/stocks/comments/mock_003/",
        created_utc=1750880000.0,
        score=389,
    ),
]


def get_mock_posts(exclude_ids=None) -> list[RedditPost]:
    """가짜 글 리스트를 반환한다. exclude_ids 에 든 글은 제외(중복 방지 확인용)."""
    exclude = set(exclude_ids or [])
    return [p for p in _MOCK_POSTS if p.id not in exclude]
