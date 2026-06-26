# CLAUDE.md

이 파일은 Claude Code가 작업 시작 시 자동으로 읽는 프로젝트 가이드입니다.
아래의 결정사항과 제약을 항상 지켜주세요.

---

## 프로젝트 개요

내가 팔로우하는 Reddit(추후 X/트위터) 계정의 새 글을 수집해서, 그 글이 주장하는
내용을 신뢰할 만한 뉴스 소스와 **교차검증(corroboration)** 한 뒤,
매일 아침 Discord로 다이제스트를 보내는 자동화 시스템.

핵심 도구는 **MCP(Model Context Protocol) 서버**로 구현하고,
LLM 에이전트가 이 도구들을 호출해서 워크플로를 수행한다.

## ★ 가장 중요한 설계 원칙 (절대 어기지 말 것)

이 시스템은 글의 **진위(진짜/가짜)를 판정하지 않는다.**
"이건 가짜뉴스다" 같은 단정은 만들지 않는다. 이유:
- 모델은 진실 여부를 알 수 없고, 틀린 판정은 또 다른 허위정보가 된다.

대신 **교차검증 결과만 제시**한다. 각 주장(claim)에 대해:
- `확인됨(corroborated)` — 신뢰 가능한 소스에서 같은 내용 보도
- `반박됨(contradicted)` — 소스가 반대되는 내용을 보도
- `미보도(uncovered)` — 관련 보도를 찾지 못함

그리고 **항상 근거 링크를 함께** 제시한다. 최종 판단은 사용자가 한다.
다이제스트의 어조는 단정이 아니라 "참고 정보 묶음"이어야 한다.

### 이 원칙을 코드로 강제하는 법 (보강)

`assess_claim`의 LLM 프롬프트에 다음을 못박는다:
- "제공된 기사 본문/요약에 있는 내용'만' 근거로 판단하라. 네 사전지식·추론으로
  사실을 만들지 마라."
- 출력에 반드시 `source_idx`(근거가 된 기사 번호)를 포함시키고, 근거가 없으면
  `uncovered`로 보낸다. 근거 없는 `corroborated`/`contradicted`는 금지.
- verdict는 위 3종 + `insufficient`(판단 불충분)만 허용. 그 외 자유서술 금지.

---

## 기술 스택

- 언어: Python 3.11+
- MCP: **공식 Python SDK 내장 FastMCP** 사용.
  - import: `from mcp.server.fastmcp import FastMCP`
  - 설치: `uv add "mcp[cli]"` (또는 `pip install "mcp[cli]"`)
  - ⚠️ 버전 핀: 공식 SDK는 v2가 곧 정식 전환되며 호환성 변경이 예상됨.
    당분간 `mcp>=1.27,<2` 로 상한을 걸어 안정 버전에 고정할 것.
  - ⚠️ 이름 혼동 주의: 별도 PyPI 패키지인 `fastmcp`(3.x, `from fastmcp import ...`)
    와 다름. 이 프로젝트는 **공식 SDK 내장본**(`mcp.server.fastmcp`)을 쓴다.
    둘을 섞지 말 것.
  - 정확한 데코레이터/반환 형식은 작업 시점 SDK 문서로 재확인. 일반 형태:
    `@mcp.tool()` 데코레이터 + 타입힌트 + 한국어 docstring(도구 설명으로 쓰임).
  - ⚠️ 반환값 함정: 도구가 raw dict를 반환하면 일부 클라이언트(Claude Desktop)
    에서 출력이 잘릴 수 있음. 도구 반환은 **문자열(JSON 직렬화 문자열 권장)**로
    감싸고, Inspector(`mcp dev`)와 Claude Desktop 양쪽에서 확인할 것.
- Reddit 수집: PRAW (개인용 무료 OAuth)
- 뉴스 검색: `search_news` 도구 내부에서 처리. 소스는 교체 가능하게 추상화.
  - 시작 후보: Currents API(무료 일 ~600요청, 상업 허용) 또는 NewsAPI 무료 티어.
    NewsAPI 무료는 기사 24시간 지연·비상업 제한이 있으나, **매일 아침 다이제스트**
    용도엔 지연이 큰 문제가 아님(서버사이드 호출이라 CORS 제한도 무관).
  - 최종 목표(미국주식)로 확장 시 Finnhub/Marketaux 같은 금융 특화 API로 교체.
  - 신뢰 소스 allowlist(아래 "교차검증 품질" 참고)로 필터링.
- Discord 전송: 봇 없이 **Incoming Webhook** URL로 POST (httpx 또는 requests)
- 스케줄링: 로컬 cron / macOS launchd, 또는 `schedule` 라이브러리
- LLM 호출: Anthropic SDK (`anthropic`). 모델은 비용/품질 균형상 Sonnet 기본.
- 비밀값: 모두 `.env`로 관리 (`.env.example` 함께 제공, `.env`는 .gitignore)

---

## 아키텍처 (보강: 서버는 수동적 — 자동 실행엔 드라이버가 필요)

```
데이터 소스(Reddit·X) → 핵심 함수(core) → ┬─ MCP 서버(대화형, Claude Desktop)
                                          └─ 일일 실행 스크립트(cron) → Discord
```

★ 핵심 이해: **MCP 서버는 스스로 실행되지 않는다.** 클라이언트(호스트)가
도구를 호출해줘야만 동작하는 수동적 제공자다. 따라서 "매일 아침 1회 실행"은
서버가 아니라 **별도의 드라이버(클라이언트)**가 담당한다.

이를 위해 로직을 두 계층으로 분리한다:

1. **`core/` — MCP에 의존하지 않는 순수 함수.**
   `get_reddit_posts()`, `extract_claims()`, `search_news()`,
   `assess_claim()`, `send_discord()` 의 실제 구현은 전부 여기에 둔다.
   단독으로 import·테스트·호출 가능해야 한다.

2. **`server.py` — FastMCP 래퍼.**
   `@mcp.tool()`로 core 함수를 얇게 감싸기만 한다(비즈니스 로직 중복 금지).
   용도: 3단계 대화형 동작 확인(Claude Desktop에서 "오늘 새 글 정리해줘").

3. **`daily_run.py` — 자동 실행 엔트리포인트(5단계).** 두 방식 중 택1:
   - (A) **권장 — 결정적 파이프라인**: core 함수를 정해진 순서대로 직접 호출.
     LLM은 `extract_claims`/`assess_claim`에서만 부른다. 예측 가능·저비용.
     MCP 서버는 수동/대화형 용도로 계속 유지.
   - (B) 에이전트 루프: Anthropic/Agent SDK로 MCP 서버에 붙어 모델이 도구 호출
     순서를 스스로 정하게 함. 더 "에이전트답지만" 토큰·비변동성 비용이 큼.
   처음엔 (A)로 가고, 학습 목적이면 나중에 (B)를 실험.

MCP 서버가 노출할 도구(= core 함수의 얇은 래퍼):
- `get_reddit_posts(subreddits, since)` — 새 글 수집
- `extract_claims(text)` — 글에서 검증 가능한 주장 추출
- `search_news(claim)` — 신뢰 소스에서 해당 주장 검색, 근거 후보 반환
- `assess_claim(claim, news_results)` — 확인/반박/미보도 + 근거 링크
- `send_discord(message)` — 웹훅으로 다이제스트 전송

트위터(X)는 2026년 기준 무료 읽기 API가 없으므로(종량제·유료),
**처음에는 구현하지 않는다.** 소스 계층을 추상화해두어 나중에
어댑터만 추가하면 붙도록 설계할 것.

---

## 파일 구조 (보강)

```
follow-digest/
├── CLAUDE.md
├── .env.example
├── .env                 # .gitignore (커밋 금지)
├── .gitignore
├── pyproject.toml       # uv 기준
├── core/
│   ├── __init__.py
│   ├── reddit.py        # get_reddit_posts
│   ├── claims.py        # extract_claims
│   ├── news.py          # search_news (+ 소스 어댑터 추상화)
│   ├── assess.py        # assess_claim (grounding 규칙 강제)
│   ├── discord.py       # send_discord
│   └── cache.py         # 처리한 글/claim id 캐싱 (SQLite)
├── server.py            # FastMCP 래퍼 (대화형)
├── daily_run.py         # cron 엔트리포인트 (자동, 방식 A)
└── tests/
    └── ...              # core 함수 단위 테스트
```

## .env.example (보강 — 필요한 키 목록)

```
# Reddit (https://www.reddit.com/prefs/apps 에서 script 타입 앱 생성)
REDDIT_CLIENT_ID=
REDDIT_CLIENT_SECRET=
REDDIT_USER_AGENT=follow-digest by u/your_username

# 뉴스 API (시작: Currents 또는 NewsAPI)
NEWS_API_KEY=

# Anthropic
ANTHROPIC_API_KEY=

# Discord (채널 설정 → 연동 → 웹훅 생성)
DISCORD_WEBHOOK_URL=
```

## 캐시 데이터 모델 (보강 — SQLite)

중복 비용/중복 알림 방지는 **글 단위 + claim 단위** 두 곳에서 막는다.

```sql
-- 처리한 레딧 글
CREATE TABLE IF NOT EXISTS seen_posts (
    post_id      TEXT PRIMARY KEY,
    subreddit    TEXT,
    processed_at REAL
);

-- 검증한 claim (백테스트용 로그 겸용 — 나중에 가격 데이터와 대조)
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
```

`get_reddit_posts`는 `seen_posts`에 없는 글만 반환하도록 필터링한다.

---

## 교차검증 품질 (보강 — 신뢰 소스 allowlist)

"신뢰 가능한 소스"를 코드에서 명시적으로 정의한다. `search_news` 결과를
allowlist 도메인으로 필터링하거나 가중치를 준다. 예시(원하는 대로 조정):

```
reuters.com, apnews.com, bloomberg.com, wsj.com, ft.com,
cnbc.com, bbc.com, npr.org, theguardian.com
```

- allowlist에 없는 출처만 나오면 `uncovered`에 가깝게 취급한다.
- 출처가 부족하면 무리하게 판정하지 말고 `insufficient`로 보낸다.

## 디스코드 다이제스트 포맷 (보강)

- 메시지/임베드에는 길이 제한이 있다(메시지 본문 ~2000자, 임베드 description
  ~4096자, 임베드 총합/개수 제한). 글이 많으면 **여러 메시지로 분할** 전송.
- 글 1건 = 임베드 1개 권장. 필드 구성:
  - 제목(원글 링크), 출처(서브레딧/계정), 추출된 claim,
    verdict(색상으로도 구분: 확인=초록, 반박=빨강, 미보도=회색, 불충분=노랑),
    confidence, 근거 기사 링크 목록.
- 다이제스트 상단에 "이 묶음은 사실 판정이 아니라 교차검증 참고 정보"라는
  한 줄 고지를 항상 포함(★ 설계 원칙 준수).

---

## 단계별 진행 (이 순서대로, 한 단계씩)

각 단계가 끝나면 멈추고 내가 직접 동작을 확인한 뒤 다음 단계로 넘어간다.
한 번에 전부 만들지 말 것. 각 단계의 **검증 방법**도 함께 명시한다.

1. **Discord 웹훅 전송** — `core/discord.py`의 `send_discord`만 만들어
   한 줄 메시지 전송 성공.
   - 검증: 스크립트 실행 → 실제 디스코드 채널에 메시지가 보이면 통과.
2. **Reddit 수집** — `core/reddit.py`로 새 글을 가져와 그대로 Discord로 전송.
   - 검증: 최근 글 제목/링크가 채널에 도착. `seen_posts` 캐시로 재실행 시
     중복 전송이 없으면 통과.
3. **MCP 서버화** — 1·2를 `server.py`에서 FastMCP 도구로 등록.
   - 검증: `mcp dev server.py`로 Inspector에서 도구 호출 확인 →
     Claude Desktop에 붙여 "오늘 새 글 정리해줘"가 동작하면 통과.
4. **교차검증** — `extract_claims` + `search_news` + `assess_claim` 추가.
   여기가 핵심 NLP 부분. grounding 규칙(위)을 반드시 적용.
   - 검증: 알려진 사례로 verdict + 근거 링크가 합리적으로 나오는지,
     근거 없는 단정이 안 나오는지 확인.
5. **자동 실행** — `daily_run.py`(방식 A)를 cron/launchd로 매일 아침 1회 실행.
   - 검증: 수동으로 1회 실행해 다이제스트 도착 확인 후 스케줄 등록.

---

## 코딩 규칙

- 한 단계 = 작은 커밋. 큰 변경을 한 번에 몰지 말 것.
- 모든 외부 호출(Reddit, 뉴스, Discord, LLM)은 함수로 분리하고 에러 처리.
  - 네트워크 호출에는 타임아웃 + 간단한 재시도(지수 백오프) 적용.
  - 외부 호출 실패가 전체 실행을 죽이지 않게: 글 1건 실패는 로깅 후 건너뛰고
    다음 글 진행.
- 비밀값을 코드에 하드코딩하지 말 것. `.env` + 환경변수만 사용.
- 같은 글/claim 재조회로 인한 중복 비용·중복 알림을 막기 위해
  처리한 글 id를 로컬에 캐싱(SQLite). claim 결과도 `assessed_claims`에 적재.
- LLM 비용 관리: 저품질 글을 미리 거른다(예: upvote/score 임계값, 본문 길이
  하한). `extract_claims`에서 검증 가능한 주장이 없으면 이후 단계 호출 생략.
- 핵심 로직은 `core/`에 두고 `server.py`/`daily_run.py`는 얇게 유지(중복 금지).
- 로깅: 표준 `logging` 사용. 각 외부 호출과 verdict를 INFO로 기록.
- 주석과 커밋 메시지는 한국어로.
