"""1단계 동작 확인용 스크립트.

사용법 (프로젝트 루트에서):
    .venv/bin/python scripts/test_discord.py
    .venv/bin/python scripts/test_discord.py "원하는 메시지"

.env 의 DISCORD_WEBHOOK_URL 로 한 줄 메시지를 전송한다.
"""

from __future__ import annotations

import sys
from pathlib import Path

# src 레이아웃을 import 경로에 추가 (설치 없이 실행하기 위함).
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from crosscheck.discord_client import send_discord  # noqa: E402


def main() -> int:
    message = sys.argv[1] if len(sys.argv) > 1 else "✅ crosscheck 1단계 테스트: Discord 웹훅 연결 성공!"
    try:
        send_discord(message)
    except Exception as exc:  # noqa: BLE001 - 사용자에게 원인 그대로 보여준다.
        print(f"전송 실패: {exc}", file=sys.stderr)
        return 1
    print("전송 성공! Discord 채널을 확인하세요.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
