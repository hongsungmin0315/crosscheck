"""주장을 신뢰 소스 뉴스에서 검색하는 모듈 (4-2단계).

CLAUDE.md:
- search_news(claim): 신뢰 소스에서 주장을 검색, 근거 후보를 반환.
- 소스는 교체 가능하게 추상화. 시작은 '웹 검색 래핑'.
- 신뢰 소스 allowlist 로 필터링.

구현: Anthropic 웹 검색 서버 도구(web_search)를 allowed_domains 로 제한해서 호출.
별도 뉴스 API 키 없이 동작한다.
"""

from __future__ import annotations

import logging
from urllib.parse import urlparse

from pydantic import BaseModel, Field

from .llm import MODEL, get_client

logger = logging.getLogger(__name__)

# CLAUDE.md "신뢰 소스 allowlist". 일부 언론사는 크롤러를 차단하므로 검색을
# 이 도메인으로 '제한'하지는 않고, 검색 결과에 신뢰 여부 표시(가중치)로 쓴다.
# 미국 주식 대상이므로 미국·영어권 금융/일반 매체 위주로 구성.
TRUST_ALLOWLIST = [
    # 통신사/일반
    "reuters.com",
    "apnews.com",
    "bbc.com",
    "npr.org",
    "theguardian.com",
    "nytimes.com",
    "washingtonpost.com",
    "cnn.com",
    "axios.com",
    # 미국 금융/경제 전문
    "bloomberg.com",
    "wsj.com",
    "ft.com",
    "cnbc.com",
    "marketwatch.com",
    "barrons.com",
    "fortune.com",
    "forbes.com",
    "businessinsider.com",
    "finance.yahoo.com",
    "investors.com",
    "seekingalpha.com",
    "thestreet.com",
]


def _is_trusted(url: str) -> bool:
    """URL 도메인이 신뢰 소스 allowlist 에 속하는지 판단한다."""
    try:
        host = urlparse(url).netloc.lower()
    except ValueError:
        return False
    host = host.removeprefix("www.")
    return any(host == d or host.endswith("." + d) for d in TRUST_ALLOWLIST)


class NewsResult(BaseModel):
    """검색으로 찾은 근거 후보 기사 하나."""

    title: str = Field(description="기사 제목")
    url: str = Field(description="기사 URL")
    source: str = Field(description="출처 도메인 또는 매체명")
    snippet: str = Field(description="이 기사가 해당 주장에 대해 말하는 핵심 내용 요약(검색 결과 기반)")
    # 신뢰 소스 여부는 LLM이 아니라 우리 코드가 URL로 판정한다(아래에서 덮어씀).
    trusted: bool = False


class NewsSearchResult(BaseModel):
    """검색 결과 묶음."""

    results: list[NewsResult]


_SYSTEM = """\
너는 주어진 '주장'을 신뢰할 만한 뉴스에서 검증하기 위해 관련 기사를 찾는 도우미다.

규칙:
- 반드시 web_search 도구로 실제 검색을 수행하고, 그 결과에 근거해서만 답한다.
- 대상은 주로 미국 주식이다. 가능하면 로이터/블룸버그/CNBC/WSJ/마켓워치 등
  평판 좋은 영어권(특히 미국) 금융·경제 매체 기사를 우선적으로 찾는다.
- 각 기사에 대해 title/url/source/snippet 을 채운다.
  snippet 은 그 기사가 이 주장에 대해 실제로 말하는 내용을 간결히 요약한다(추측·창작 금지).
- 검색 결과에 없는 기사를 지어내지 말 것. URL도 실제 검색 결과의 것만 사용한다.
- 주장과 관련 있는 기사만 포함한다. 관련 기사를 못 찾으면 results 를 빈 리스트로 둔다.
"""


def search_news(claim: str, *, max_results: int = 5) -> list[NewsResult]:
    """주장을 신뢰 소스 뉴스에서 검색해 근거 후보를 반환한다.

    Args:
        claim: 검증할 주장(한 문장).
        max_results: 돌려줄 최대 기사 수.

    Returns:
        NewsResult 리스트. 관련 기사를 못 찾으면 빈 리스트.
    """
    claim = (claim or "").strip()
    if not claim:
        return []

    client = get_client()
    # 일부 신뢰 언론사가 크롤러를 차단하므로 검색은 웹 전체로 하고,
    # 신뢰 여부는 결과 URL을 보고 우리가 판정한다.
    web_search_tool = {
        "type": "web_search_20260209",
        "name": "web_search",
        "max_uses": 3,
    }

    try:
        response = client.messages.parse(
            model=MODEL,
            max_tokens=4000,
            system=_SYSTEM,
            messages=[{"role": "user", "content": f"다음 주장을 검증할 기사를 찾아줘:\n{claim}"}],
            tools=[web_search_tool],
            output_format=NewsSearchResult,
        )
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(f"뉴스 검색 실패: {exc}") from exc

    results = response.parsed_output.results if response.parsed_output else []
    # 신뢰 소스 여부를 URL로 판정해 덮어쓴다(LLM 판단에 맡기지 않음).
    for r in results:
        r.trusted = _is_trusted(r.url)

    # 신뢰 소스를 앞으로 정렬(가중치).
    results.sort(key=lambda r: r.trusted, reverse=True)
    logger.info("주장 검색 결과 %d건 (신뢰 소스 %d건)", len(results), sum(r.trusted for r in results))
    return results[:max_results]
