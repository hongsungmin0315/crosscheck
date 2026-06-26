"""처리한 글/claim 을 기록하는 SQLite 캐시.

CLAUDE.md 규칙: 중복 비용·중복 알림 방지는 글 단위 + claim 단위 두 곳에서 막는다.
- seen_posts: 이미 전송한 레딧 글 (2단계부터 사용)
- assessed_claims: 검증한 claim 로그 (4단계부터 사용; 지금은 테이블만 미리 생성)
"""

from __future__ import annotations

import json
import logging
import sqlite3
import time
from pathlib import Path

logger = logging.getLogger(__name__)

# 프로젝트 루트의 state/crosscheck.sqlite 에 저장 (state/ 는 .gitignore 처리됨).
_PROJECT_ROOT = Path(__file__).resolve().parents[1]
_DEFAULT_PATH = _PROJECT_ROOT / "state" / "crosscheck.sqlite"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS seen_posts (
    post_id      TEXT PRIMARY KEY,
    subreddit    TEXT,
    processed_at REAL
);

CREATE TABLE IF NOT EXISTS assessed_claims (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    post_id      TEXT,
    claim        TEXT,
    tickers      TEXT,        -- JSON 배열 문자열
    verdict      TEXT,        -- corroborated/contradicted/uncovered/insufficient
    confidence   INTEGER,
    source_urls  TEXT,        -- JSON 배열 문자열
    assessed_at  REAL
);
"""


class Cache:
    """SQLite 기반 처리 기록 저장소. with 문으로 쓰면 자동으로 닫힌다."""

    def __init__(self, path: Path = _DEFAULT_PATH) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(self.path))
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(_SCHEMA)
        self.conn.commit()

    # --- 컨텍스트 매니저 지원 (with Cache() as cache: ...) ---
    def __enter__(self) -> "Cache":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def close(self) -> None:
        self.conn.close()

    # --- 글(seen_posts) ---
    def is_seen(self, post_id: str) -> bool:
        """이 글을 이미 처리했는지 확인."""
        cur = self.conn.execute(
            "SELECT 1 FROM seen_posts WHERE post_id = ?", (post_id,)
        )
        return cur.fetchone() is not None

    def seen_ids(self) -> set[str]:
        """기록된 모든 글 id 집합 (get_reddit_posts 의 exclude_ids 로 전달용)."""
        cur = self.conn.execute("SELECT post_id FROM seen_posts")
        return {row["post_id"] for row in cur.fetchall()}

    def mark_seen(self, post_id: str, subreddit: str) -> None:
        """글을 처리됨으로 기록 (이미 있으면 무시)."""
        self.conn.execute(
            "INSERT OR IGNORE INTO seen_posts (post_id, subreddit, processed_at) "
            "VALUES (?, ?, ?)",
            (post_id, subreddit, time.time()),
        )
        self.conn.commit()

    # --- claim(assessed_claims) — 4단계에서 사용 ---
    def record_assessment(
        self,
        *,
        post_id: str,
        claim: str,
        tickers: list[str],
        verdict: str,
        confidence: int,
        source_urls: list[str],
    ) -> None:
        """검증한 claim 결과를 적재한다 (백테스트/중복방지용)."""
        self.conn.execute(
            "INSERT INTO assessed_claims "
            "(post_id, claim, tickers, verdict, confidence, source_urls, assessed_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                post_id,
                claim,
                json.dumps(tickers, ensure_ascii=False),
                verdict,
                confidence,
                json.dumps(source_urls, ensure_ascii=False),
                time.time(),
            ),
        )
        self.conn.commit()
