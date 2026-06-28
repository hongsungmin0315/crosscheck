"""글에서 검증 가능한 주장(claim)을 추출하는 모듈 (4단계).

CLAUDE.md:
- extract_claims(text): 글에서 검증 가능한 주장을 추출.
- LLM 비용 관리: 검증 가능한 주장이 없으면 빈 리스트 → 이후 단계 호출 생략.
- 출력은 자유서술이 아니라 구조화(Pydantic 스키마)로 강제.
"""

from __future__ import annotations

import logging

from pydantic import BaseModel, Field

from .llm import MODEL, get_client

logger = logging.getLogger(__name__)


class Claim(BaseModel):
    """검증 가능한 주장 하나."""

    claim: str = Field(description="검증 가능한 사실 주장. 뉴스 검색에 쓸 수 있게 간결한 한 문장으로 재서술.")
    tickers: list[str] = Field(
        default_factory=list,
        description="이 주장과 명확히 관련된 미국 주식 티커(예: AAPL, NVDA). 없으면 빈 리스트.",
    )


class ClaimExtraction(BaseModel):
    """추출 결과 묶음."""

    claims: list[Claim]


_SYSTEM = """\
너는 소셜미디어 글에서 '검증 가능한 사실 주장'만 골라내는 도우미다.

규칙:
- 검증 가능한 주장 = 뉴스/공개 자료로 사실 여부를 대조할 수 있는 구체적 진술
  (예: "X사가 Y를 인수했다", "Z국이 금리를 0.5%p 올렸다").
- 다음은 제외한다: 개인 의견·감상, 질문, 농담, 막연한 예측("오를 듯"),
  검증 불가능한 주관적 표현.
- 각 주장은 원문 언어로, 뉴스 검색에 쓰기 좋게 간결한 한 문장으로 재서술한다.
- 주장에 명확히 관련된 미국 주식 티커가 있으면 tickers에 넣는다(추측 금지).
- 검증 가능한 주장이 하나도 없으면 claims를 빈 리스트로 둔다.
- 없는 내용을 지어내지 말 것. 글에 실제로 있는 주장만 추출한다.
"""


def extract_claims(text: str) -> list[Claim]:
    """글 본문에서 검증 가능한 주장 리스트를 추출한다.

    Args:
        text: 글 제목 + 본문 등.

    Returns:
        Claim 리스트. 검증 가능한 주장이 없으면 빈 리스트.
    """
    text = (text or "").strip()
    if not text:
        return []

    client = get_client()
    try:
        response = client.messages.parse(
            model=MODEL,
            max_tokens=2000,
            system=_SYSTEM,
            messages=[{"role": "user", "content": text}],
            output_format=ClaimExtraction,
        )
    except Exception as exc:  # noqa: BLE001 - 통일된 에러로 감싼다.
        raise RuntimeError(f"주장 추출 실패: {exc}") from exc

    claims = response.parsed_output.claims if response.parsed_output else []
    logger.info("주장 %d개 추출", len(claims))
    return claims
