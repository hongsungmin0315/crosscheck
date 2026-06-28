"""FastMCP 래퍼 (3단계, 대화형).

CLAUDE.md 아키텍처: core 함수를 @mcp.tool() 로 얇게 감싸기만 한다 (로직 중복 금지).
- 공식 SDK 내장 FastMCP 사용: from mcp.server.fastmcp import FastMCP
  (별도 PyPI 패키지 fastmcp 와 혼동 금지)
- 도구 반환은 문자열(JSON)로 감싼다 (raw dict 반환 시 일부 클라이언트에서 잘림).

실행:
    개발용 Inspector:  .venv/bin/mcp dev server.py
    Claude Desktop 등록: README 참고
"""

from __future__ import annotations

import json
import logging
import os

from mcp.server.fastmcp import FastMCP

from core.assess import assess_claim as _assess_claim
from core.claims import extract_claims as _extract_claims
from core.discord import send_discord as _send_discord
from core.mock_data import get_mock_posts
from core.news import NewsResult, search_news as _search_news
from core.reddit import RedditPost, get_reddit_posts as _get_reddit_posts

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

mcp = FastMCP("crosscheck")


def _posts_to_json(posts: list[RedditPost], note: str = "") -> str:
    """RedditPost 리스트를 JSON 문자열로 직렬화한다."""
    payload = {
        "note": note,
        "count": len(posts),
        "posts": [
            {
                "id": p.id,
                "subreddit": p.subreddit,
                "title": p.title,
                "author": p.author,
                "score": p.score,
                "url": p.url,
                "permalink": p.permalink,
                "selftext": p.selftext[:500],  # 본문은 길 수 있어 앞부분만
            }
            for p in posts
        ],
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


@mcp.tool()
def get_reddit_posts(subreddits: list[str], limit: int = 5) -> str:
    """지정한 서브레딧들에서 최신 글을 가져온다.

    Reddit API 키(.env)가 없으면 자동으로 가짜(목업) 데이터를 반환한다.

    Args:
        subreddits: 수집할 서브레딧 이름 리스트 (예: ["stocks", "investing"]).
        limit: 서브레딧당 가져올 최대 글 수.

    Returns:
        글 목록을 담은 JSON 문자열. (id/제목/작성자/점수/링크 포함)
    """
    # Reddit 키가 없으면 목업으로 폴백 (키 없이도 대화형 테스트 가능).
    if not os.getenv("REDDIT_CLIENT_ID"):
        posts = get_mock_posts()
        return _posts_to_json(posts, note="[목업] Reddit 키가 없어 가짜 데이터를 반환했습니다.")

    posts = _get_reddit_posts(subreddits, limit=limit)
    return _posts_to_json(posts, note=f"{len(posts)}개 글 수집됨")


@mcp.tool()
def extract_claims(text: str) -> str:
    """글 본문에서 검증 가능한 사실 주장을 추출한다 (의견/질문 제외).

    Args:
        text: 글 제목 + 본문.

    Returns:
        주장 목록 JSON 문자열. (claim 텍스트 + 관련 미국주식 티커)
    """
    claims = _extract_claims(text)
    payload = {"count": len(claims), "claims": [c.model_dump() for c in claims]}
    return json.dumps(payload, ensure_ascii=False, indent=2)


@mcp.tool()
def search_news(claim: str) -> str:
    """주장을 신뢰 소스 뉴스에서 검색해 근거 후보를 반환한다.

    Args:
        claim: 검증할 주장(한 문장).

    Returns:
        근거 후보 기사 목록 JSON 문자열. (제목/URL/출처/요약/신뢰여부)
    """
    results = _search_news(claim)
    payload = {"count": len(results), "results": [r.model_dump() for r in results]}
    return json.dumps(payload, ensure_ascii=False, indent=2)


@mcp.tool()
def assess_claim(claim: str, news_results_json: str) -> str:
    """주장을 뉴스 근거와 대조해 교차검증 판정을 낸다 (진위 판정 아님).

    Args:
        claim: 검증할 주장.
        news_results_json: search_news 가 돌려준 JSON 문자열.

    Returns:
        판정 JSON 문자열. (verdict/confidence/source_idxs/reasoning)
    """
    data = json.loads(news_results_json)
    results = [NewsResult(**r) for r in data.get("results", [])]
    assessment = _assess_claim(claim, results)
    return json.dumps(assessment.model_dump(), ensure_ascii=False, indent=2)


@mcp.tool()
def send_discord(message: str) -> str:
    """Discord 웹훅으로 메시지 한 개를 전송한다.

    Args:
        message: 보낼 텍스트 (다이제스트 등).

    Returns:
        전송 결과를 담은 JSON 문자열.
    """
    try:
        _send_discord(message)
    except Exception as exc:  # noqa: BLE001 - 결과를 문자열로 돌려준다.
        return json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False)
    return json.dumps({"ok": True, "sent_chars": len(message)}, ensure_ascii=False)


if __name__ == "__main__":
    # 기본 stdio 트랜스포트로 실행 (Claude Desktop 이 이 방식으로 붙는다).
    mcp.run()
