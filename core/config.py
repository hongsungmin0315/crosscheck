"""비밀값/설정 로딩. 모든 비밀값은 .env(환경변수)에서만 읽는다 (하드코딩 금지)."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

# 프로젝트 루트의 .env 를 한 번 로드한다. (core/ 의 한 단계 위가 루트)
_PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(_PROJECT_ROOT / ".env")


def get_required(key: str) -> str:
    """필수 환경변수를 읽는다. 없거나 비어 있으면 명확한 에러를 던진다."""
    value = os.getenv(key, "").strip()
    if not value:
        raise RuntimeError(
            f"환경변수 {key} 가 설정되지 않았습니다. "
            f".env.example 을 복사해 .env 를 만들고 값을 채워주세요."
        )
    return value


def get_optional(key: str, default: str = "") -> str:
    """선택 환경변수를 읽는다. 없으면 기본값."""
    return os.getenv(key, default).strip()
