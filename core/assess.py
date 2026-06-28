"""주장을 뉴스 근거와 대조해 교차검증 판정을 내리는 모듈 (4-3단계).

CLAUDE.md ★설계 원칙을 코드로 강제한다:
- 진위(진짜/가짜) 판정 금지. 교차검증 결과만 제시.
- verdict는 4종만 허용: corroborated / contradicted / uncovered / insufficient.
- 제공된 기사 내용'만' 근거로 판단. 사전지식·추론으로 사실 창작 금지.
- 근거(source_idxs) 필수. 근거 없는 corroborated/contradicted 금지 → uncovered.
"""

from __future__ import annotations

import logging
from typing import Literal

from pydantic import BaseModel, Field

from .llm import MODEL, get_client
from .news import NewsResult

logger = logging.getLogger(__name__)

Verdict = Literal["corroborated", "contradicted", "uncovered", "insufficient"]


class Assessment(BaseModel):
    """한 주장에 대한 교차검증 결과."""

    verdict: Verdict = Field(
        description="corroborated(확인)/contradicted(반박)/uncovered(미보도)/insufficient(불충분) 중 하나",
    )
    confidence: int = Field(description="판단 확신도 0~100", ge=0, le=100)
    source_idxs: list[int] = Field(
        default_factory=list,
        description="판단 근거가 된 기사 번호(1부터). corroborated/contradicted는 반드시 1개 이상.",
    )
    reasoning: str = Field(description="제공된 기사 내용에 근거한 간단한 설명(1~2문장)")


_SYSTEM = """\
너는 어떤 '주장'을 '제공된 뉴스 기사 요약들'과 대조해 교차검증하는 도우미다.
진위(진짜/가짜)를 판정하지 말고, 오직 교차검증 결과만 낸다.

절대 규칙:
- 제공된 기사 요약에 있는 내용'만' 근거로 판단한다.
  너의 사전지식이나 추론으로 사실을 만들어내지 마라.
- verdict는 다음 4가지 중 하나만 쓴다:
  - corroborated: 기사들이 주장과 '같은 내용'을 보도함.
  - contradicted: 기사들이 주장과 '반대되는 내용'을 보도함.
  - uncovered: 주장과 관련된 보도를 찾지 못함(기사가 무관하거나 없음).
  - insufficient: 관련은 있으나 확인/반박을 판단하기엔 근거가 불충분함.
- corroborated 또는 contradicted로 판단하려면 반드시 그 근거가 된 기사 번호를
  source_idxs(1부터)에 넣는다. 근거 기사를 댈 수 없으면 corroborated/contradicted를
  쓰지 말고 uncovered 또는 insufficient로 한다.
- 신뢰 소스(🟢)가 없고 일반 출처(⚪)만 있을 땐 더 신중히 보고 confidence를 낮춘다.
- reasoning은 기사 내용에 근거해 한두 문장으로만 쓴다. 단정적 어조를 피한다.
"""


def _format_results(news_results: list[NewsResult]) -> str:
    """기사 목록을 LLM 입력용 번호 매긴 텍스트로 만든다."""
    lines = []
    for i, r in enumerate(news_results, 1):  # 1부터: source_idxs와 일치
        badge = "🟢신뢰소스" if r.trusted else "⚪일반출처"
        lines.append(f"[기사 {i}] ({badge}, {r.source})\n제목: {r.title}\n요약: {r.snippet}")
    return "\n\n".join(lines)


def assess_claim(claim: str, news_results: list[NewsResult]) -> Assessment:
    """주장을 뉴스 근거와 대조해 교차검증 판정을 반환한다.

    Args:
        claim: 검증할 주장.
        news_results: search_news 가 찾은 근거 후보들.

    Returns:
        Assessment. 근거가 없으면(기사 0건) LLM 호출 없이 uncovered.
    """
    claim = (claim or "").strip()
    # 근거 후보가 없으면 호출 없이 미보도 처리(비용 절약).
    if not claim or not news_results:
        return Assessment(verdict="uncovered", confidence=0, source_idxs=[], reasoning="관련 보도를 찾지 못함.")

    client = get_client()
    user = f"주장:\n{claim}\n\n다음은 검색으로 찾은 기사 요약들이다:\n\n{_format_results(news_results)}"

    try:
        response = client.messages.parse(
            model=MODEL,
            max_tokens=1500,
            system=_SYSTEM,
            messages=[{"role": "user", "content": user}],
            output_format=Assessment,
        )
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(f"주장 판정 실패: {exc}") from exc

    result = response.parsed_output
    if result is None:
        return Assessment(verdict="insufficient", confidence=0, source_idxs=[], reasoning="판정 결과를 얻지 못함.")

    # 근거 규칙 강제: 근거 없는 corroborated/contradicted는 허용하지 않는다.
    valid_idxs = [i for i in result.source_idxs if 1 <= i <= len(news_results)]
    if result.verdict in ("corroborated", "contradicted") and not valid_idxs:
        logger.warning("근거 없는 %s → uncovered로 강등", result.verdict)
        result.verdict = "uncovered"
        result.confidence = min(result.confidence, 20)
    result.source_idxs = valid_idxs

    logger.info("판정: %s (confidence=%d, 근거 %d건)", result.verdict, result.confidence, len(valid_idxs))
    return result
