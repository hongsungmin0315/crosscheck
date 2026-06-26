"""Discord Incoming Webhook 으로 메시지를 보내는 모듈 (봇 없이 POST).

CLAUDE.md 1단계: send_discord 만 만들어 한 줄 메시지 전송에 성공한다.
모든 외부 호출은 함수로 분리하고 에러 처리한다.
"""

from __future__ import annotations

import httpx

from .config import get_required

# Discord 웹훅 content 필드 최대 길이 (초과 시 잘라서 보낸다).
_MAX_CONTENT = 2000
_TIMEOUT = 10.0


def send_discord(message: str, *, webhook_url: str | None = None) -> None:
    """Discord 웹훅으로 한 개의 메시지를 전송한다.

    Args:
        message: 보낼 텍스트.
        webhook_url: 직접 지정할 웹훅 URL. 생략하면 .env 의 DISCORD_WEBHOOK_URL 사용.

    Raises:
        ValueError: 메시지가 비어 있을 때.
        RuntimeError: 웹훅 URL 미설정 또는 전송 실패 시.
    """
    text = (message or "").strip()
    if not text:
        raise ValueError("보낼 메시지가 비어 있습니다.")

    url = webhook_url or get_required("DISCORD_WEBHOOK_URL")

    # 2000자 제한 대응: 길면 잘라서 보낸다.
    if len(text) > _MAX_CONTENT:
        text = text[: _MAX_CONTENT - 1] + "…"

    try:
        response = httpx.post(url, json={"content": text}, timeout=_TIMEOUT)
        response.raise_for_status()
    except httpx.HTTPStatusError as exc:
        raise RuntimeError(
            f"Discord 전송 실패: HTTP {exc.response.status_code} {exc.response.text}"
        ) from exc
    except httpx.HTTPError as exc:
        raise RuntimeError(f"Discord 전송 중 네트워크 오류: {exc}") from exc
