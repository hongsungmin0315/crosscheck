# crosscheck

팔로우하는 Reddit 계정/서브레딧의 새 글을 수집해, 각 글의 **주장(claim)**을
신뢰할 만한 뉴스와 **교차검증(corroboration)**한 뒤, 매일 아침 **Discord**로
다이제스트를 보내는 자동화 시스템.

> ⚠️ 이 시스템은 글의 진위(진짜/가짜)를 **판정하지 않는다.** 각 주장에 대해
> `확인됨 / 반박됨 / 미보도 / 불충분` 교차검증 결과와 **근거 링크**만 제시한다.
> 최종 판단은 사용자가 한다. (자세한 원칙은 `CLAUDE.md` 참고)

## 구조

```
데이터 소스(Reddit) → core 함수(도구 5종) ─┬─ server.py (MCP, 대화형 — Claude Desktop)
                                           └─ daily_run.py (cron/launchd, 자동) → Discord
```

- `core/` — MCP에 의존하지 않는 순수 함수 (실제 구현)
  - `discord.py` `reddit.py` `cache.py` `claims.py` `news.py` `assess.py` `pipeline.py`
- `server.py` — core 함수를 `@mcp.tool()`로 감싼 FastMCP 서버
- `daily_run.py` — 매일 아침 1회 실행하는 자동 진입점
- `scripts/` — 단계별 수동 동작 확인 스크립트

## 설치

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env   # 그리고 .env 에 키 값 채우기
```

`.env` 에 필요한 값: `DISCORD_WEBHOOK_URL`, `REDDIT_CLIENT_ID/SECRET/USER_AGENT`,
`ANTHROPIC_API_KEY`. (`.env` 는 커밋되지 않음)

## 수동 실행 / 테스트

```bash
.venv/bin/python scripts/test_discord.py            # 1단계: Discord 전송
.venv/bin/python scripts/fetch_and_send.py --mock   # 2단계: 글 수집→전송
.venv/bin/python scripts/test_claims.py             # 4-1: 주장 추출
.venv/bin/python scripts/test_news.py               # 4-2: 뉴스 검색
.venv/bin/python scripts/test_assess.py             # 4-3: 판정
.venv/bin/python scripts/test_pipeline.py --send    # 4-4: 전체 체인
.venv/bin/python daily_run.py --mock --dry-run      # 5단계: 자동 진입점
```

Reddit 실제 키가 없으면 `--mock` 으로 가짜 글을 써서 동작을 확인할 수 있다.

## 매일 자동 실행 (macOS launchd)

```bash
cp deploy/com.crosscheck.daily.plist ~/Library/LaunchAgents/
launchctl load ~/Library/LaunchAgents/com.crosscheck.daily.plist
launchctl start com.crosscheck.daily        # 즉시 한 번 실행해 테스트
```

기본 매일 08:00 실행. 시각 변경은 plist 의 Hour/Minute 수정 후 unload→load.
로그는 `state/daily_run.log` / `.err`.
