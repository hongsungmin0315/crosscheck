"""LLM(Anthropic) 호출 공통 모듈.

CLAUDE.md: LLM 호출은 Anthropic SDK(anthropic). 모델은 비용/품질 균형상 Sonnet 기본.
모델 ID와 클라이언트 생성을 여기 한 곳에 모아 교체를 쉽게 한다.
"""

from __future__ import annotations

import logging

import anthropic

from .config import get_required

logger = logging.getLogger(__name__)

# CLAUDE.md 지침: 비용/품질 균형상 Sonnet 기본.
MODEL = "claude-sonnet-4-6"


def get_client() -> anthropic.Anthropic:
    """Anthropic 클라이언트를 .env 의 ANTHROPIC_API_KEY 로 생성한다."""
    # SDK는 ANTHROPIC_API_KEY 환경변수를 자동으로 읽지만,
    # 미설정 시 친절한 에러를 주기 위해 명시적으로 확인해서 넘긴다.
    return anthropic.Anthropic(api_key=get_required("ANTHROPIC_API_KEY"))
