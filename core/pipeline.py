"""교차검증 전체 체인 (4-4단계).

글 1건 → extract_claims → (주장별) search_news → assess_claim → 다이제스트.
core 함수들만 정해진 순서로 호출하는 결정적 파이프라인(CLAUDE.md 방식 A의 토대).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

from .assess import Assessment, assess_claim
from .claims import Claim, extract_claims
from .news import NewsResult, search_news
from .reddit import RedditPost

logger = logging.getLogger(__name__)

# verdict → 사람이 읽는 라벨(다이제스트 표시용).
VERDICT_LABEL = {
    "corroborated": "✅ 확인됨",
    "contradicted": "❌ 반박됨",
    "uncovered": "⚪ 미보도",
    "insufficient": "🟡 불충분",
}

_DISCLAIMER = "ℹ️ 아래는 사실 판정이 아니라 교차검증 참고 정보입니다. 최종 판단은 직접 하세요."


@dataclass
class ClaimAssessment:
    """주장 하나에 대한 검색 + 판정 결과."""

    claim: Claim
    results: list[NewsResult]
    assessment: Assessment


@dataclass
class PostDigest:
    """글 1건의 교차검증 다이제스트."""

    post: RedditPost
    items: list[ClaimAssessment] = field(default_factory=list)


def crosscheck_post(post: RedditPost, *, max_claims: int = 3) -> PostDigest:
    """글 1건을 교차검증한다.

    Args:
        post: 검증할 Reddit 글.
        max_claims: 글당 검증할 최대 주장 수(LLM 비용 관리).

    Returns:
        PostDigest. 검증 가능한 주장이 없으면 items 가 빈 리스트.
    """
    text = f"{post.title}\n\n{post.selftext}".strip()
    claims = extract_claims(text)[:max_claims]
    if not claims:
        logger.info("r/%s 글에 검증 가능한 주장 없음 → 건너뜀", post.subreddit)
        return PostDigest(post=post, items=[])

    items: list[ClaimAssessment] = []
    for claim in claims:
        # 외부 호출 1건 실패가 전체를 죽이지 않게 개별 처리.
        try:
            results = search_news(claim.claim)
            assessment = assess_claim(claim.claim, results)
        except Exception as exc:  # noqa: BLE001
            logger.warning("주장 검증 실패(건너뜀): %s — %s", claim.claim, exc)
            continue
        items.append(ClaimAssessment(claim=claim, results=results, assessment=assessment))

    return PostDigest(post=post, items=items)


def format_digest_message(digest: PostDigest) -> str:
    """PostDigest 를 Discord 메시지 문자열로 만든다."""
    post = digest.post
    lines = [
        _DISCLAIMER,
        "",
        f"**[r/{post.subreddit}] {post.title}**",
        f"<{post.permalink}>",
    ]

    if not digest.items:
        lines.append("\n· 검증 가능한 주장을 찾지 못했습니다.")
        return "\n".join(lines)

    for item in digest.items:
        a = item.assessment
        label = VERDICT_LABEL.get(a.verdict, a.verdict)
        lines.append(f"\n· 주장: {item.claim.claim}")
        lines.append(f"  → {label} (확신도 {a.confidence}) — {a.reasoning}")
        # 근거 링크
        for idx in a.source_idxs:
            if 1 <= idx <= len(item.results):
                r = item.results[idx - 1]
                badge = "🟢" if r.trusted else "⚪"
                lines.append(f"    {badge} {r.title} <{r.url}>")

    return "\n".join(lines)
