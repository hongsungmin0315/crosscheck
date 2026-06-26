"""Discord Incoming Webhook 으로 메시지를 보내는 모듈 (봇 없이 POST).

CLAUDE.md 1단계: send_discord. 모든 외부 호출은 함수로 분리하고 에러 처리.
네트워크 호출에는 타임아웃 + 지수 백오프 재시도를 적용한다.
"""

from __future__ import annotations

import logging
import time

import httpx

from .config import get_required

logger = logging.getLogger(__name__)

# Discord 메시지 content 필드 최대 길이 (초과 시 잘라서 보낸다).
_MAX_CONTENT = 2000
_TIMEOUT = 10.0
_MAX_RETRIES = 3  # 총 시도 횟수
_BACKOFF_BASE = 1.0  # 첫 재시도 대기(초); 이후 2배씩 증가


def send_discord(message: str, *, webhook_url: str | None = None) -> None:
    """Discord 웹훅으로 한 개의 메시지를 전송한다.

    Args:
        message: 보낼 텍스트.
        webhook_url: 직접 지정할 웹훅 URL. 생략하면 .env 의 DISCORD_WEBHOOK_URL 사용.

    Raises:
        ValueError: 메시지가 비어 있을 때.
        RuntimeError: 웹훅 URL 미설정 또는 (재시도 후에도) 전송 실패 시.
    """
    text = (message or "").strip()
    if not text:
        raise ValueError("보낼 메시지가 비어 있습니다.")

    url = webhook_url or get_required("DISCORD_WEBHOOK_URL")

    # 2000자 제한 대응: 길면 잘라서 보낸다.
    if len(text) > _MAX_CONTENT:
        text = text[: _MAX_CONTENT - 1] + "…"

    last_error: Exception | None = None
    for attempt in range(1, _MAX_RETRIES + 1):
        try:
            response = httpx.post(url, json={"content": text}, timeout=_TIMEOUT)
            response.raise_for_status()
            logger.info("Discord 전송 성공 (%d자)", len(text))
            return
        except httpx.HTTPStatusError as exc:
            status = exc.response.status_code
            # 4xx(요청 자체가 잘못됨)는 재시도해도 소용없으니 즉시 실패.
            if 400 <= status < 500 and status != 429:
                raise RuntimeError(
                    f"Discord 전송 실패: HTTP {status} {exc.response.text}"
                ) from exc
            last_error = exc
        except httpx.HTTPError as exc:
            last_error = exc

        # 마지막 시도가 아니면 잠시 대기 후 재시도.
        if attempt < _MAX_RETRIES:
            wait = _BACKOFF_BASE * (2 ** (attempt - 1))
            logger.warning("Discord 전송 실패(%d/%d), %.0f초 후 재시도: %s",
                           attempt, _MAX_RETRIES, wait, last_error)
            time.sleep(wait)

    raise RuntimeError(f"Discord 전송 실패 (재시도 {_MAX_RETRIES}회 소진): {last_error}")
