"""Reddit 공개 RSS 피드로 새 글을 수집하는 어댑터 (API 키 불필요).

Reddit은 OAuth API/JSON 은 인증 없이 막지만, 서브레딧 RSS 피드
(https://www.reddit.com/r/<sub>/new/.rss)는 공개로 열어둔다.
앱 등록 없이 공개 글을 읽는 데 충분하다.

get_reddit_posts(PRAW)와 동일한 RedditPost 리스트를 돌려주므로 교체 가능하다.
"""

from __future__ import annotations

import html
import logging
import re
import time
import xml.etree.ElementTree as ET
from collections.abc import Iterable
from datetime import datetime

import httpx

from .reddit import RedditPost

logger = logging.getLogger(__name__)

_ATOM = {"a": "http://www.w3.org/2005/Atom"}
_UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) crosscheck/0.1 (personal digest)"
_TIMEOUT = 15.0
_TAG_RE = re.compile(r"<[^>]+>")


def _strip_html(text: str) -> str:
    """HTML 태그를 제거하고 엔티티를 풀어 평문으로."""
    return html.unescape(_TAG_RE.sub(" ", text or "")).strip()


def _parse_feed(xml_text: str, fallback_sub: str) -> list[RedditPost]:
    """Atom RSS 본문을 RedditPost 리스트로 파싱한다."""
    posts: list[RedditPost] = []
    root = ET.fromstring(xml_text)
    for entry in root.findall("a:entry", _ATOM):
        eid_el = entry.find("a:id", _ATOM)
        title_el = entry.find("a:title", _ATOM)
        link_el = entry.find("a:link", _ATOM)
        author_el = entry.find("a:author/a:name", _ATOM)
        updated_el = entry.find("a:updated", _ATOM)
        content_el = entry.find("a:content", _ATOM)

        # 글 id: "t3_1abcde" → "1abcde"
        raw_id = (eid_el.text if eid_el is not None else "") or ""
        post_id = raw_id.split("_", 1)[-1] if raw_id else ""
        if not post_id:
            continue

        link = link_el.get("href") if link_el is not None else ""
        author = (author_el.text or "").removeprefix("/u/") if author_el is not None else "[unknown]"

        created = 0.0
        if updated_el is not None and updated_el.text:
            try:
                created = datetime.fromisoformat(updated_el.text.replace("Z", "+00:00")).timestamp()
            except ValueError:
                created = 0.0

        posts.append(
            RedditPost(
                id=post_id,
                subreddit=fallback_sub,
                title=(title_el.text or "") if title_el is not None else "",
                author=author or "[unknown]",
                selftext=_strip_html(content_el.text if content_el is not None else ""),
                url=link,
                permalink=link,
                created_utc=created,
                score=0,  # RSS에는 점수 정보가 없다
            )
        )
    return posts


def _fetch_one(sub: str, *, limit: int) -> list[RedditPost]:
    """서브레딧 1개의 RSS를 가져와 파싱한다. 429면 백오프 후 재시도(최대 3회)."""
    url = f"https://www.reddit.com/r/{sub}/new/.rss?limit={limit}"
    for attempt in range(3):
        resp = httpx.get(url, headers={"User-Agent": _UA}, timeout=_TIMEOUT, follow_redirects=True)
        if resp.status_code == 429 and attempt < 2:
            wait = 5 * (attempt + 1)  # 5초, 10초
            logger.warning("r/%s RSS 429(요청 과다) — %d초 후 재시도", sub, wait)
            time.sleep(wait)
            continue
        resp.raise_for_status()
        return _parse_feed(resp.text, sub)
    return []


def get_reddit_posts_rss(
    subreddits: list[str],
    *,
    limit: int = 10,
    since: float | None = None,
    exclude_ids: Iterable[str] | None = None,
) -> list[RedditPost]:
    """RSS로 여러 서브레딧의 최신 글을 가져온다 (키 불필요).

    Args/Returns 는 core.reddit.get_reddit_posts 와 동일.
    """
    if not subreddits:
        return []

    exclude = set(exclude_ids or [])
    posts: list[RedditPost] = []
    for i, sub in enumerate(subreddits):
        if i > 0:
            time.sleep(2)  # 예의상 간격 (rate limit 회피)
        try:
            fetched = _fetch_one(sub, limit=limit)
        except Exception as exc:  # noqa: BLE001 - 1개 실패가 전체를 죽이지 않게
            logger.warning("r/%s RSS 수집 실패(건너뜀): %s", sub, exc)
            continue
        kept = [
            p for p in fetched
            if p.id not in exclude and (since is None or p.created_utc > since)
        ]
        logger.info("r/%s RSS 새 글 %d개", sub, len(kept))
        posts.extend(kept)

    posts.sort(key=lambda p: p.created_utc, reverse=True)
    return posts
