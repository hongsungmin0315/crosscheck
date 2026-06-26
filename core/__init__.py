"""core — MCP에 의존하지 않는 순수 함수 계층.

CLAUDE.md 아키텍처: 실제 구현(get_reddit_posts, send_discord 등)은 전부 여기에 둔다.
server.py(FastMCP 래퍼)와 daily_run.py(cron)는 이 함수들을 얇게 호출만 한다.
"""

__version__ = "0.1.0"
