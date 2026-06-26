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

## 기술 스택

- 언어: Python 3.11+
- MCP: 공식 Python SDK의 FastMCP 사용
  (정확한 import/데코레이터 형식은 작업 시점의 최신 SDK 문서를 확인해서 맞출 것)
- Reddit 수집: PRAW (개인용 무료 OAuth)
- 뉴스 검색: `search_news` 도구 내부에서 처리. 시작은 무료 뉴스 API
  (예: NewsAPI 무료 티어) 또는 웹 검색 래핑. 소스는 교체 가능하게 추상화.
- Discord 전송: 봇 없이 **Incoming Webhook** URL로 POST (httpx 또는 requests)
- 스케줄링: 로컬 cron / macOS launchd, 또는 `schedule` 라이브러리
- 비밀값: 모두 `.env`로 관리 (`.env.example` 함께 제공, `.env`는 .gitignore)

## 아키텍처

```
데이터 소스(Reddit·X) → MCP 서버(도구 4~5종) → 에이전트 루프(매일 아침) → Discord
```

MCP 서버가 노출할 도구:
- `get_reddit_posts(subreddits, since)` — 새 글 수집
- `extract_claims(text)` — 글에서 검증 가능한 주장 추출
- `search_news(claim)` — 신뢰 소스에서 해당 주장 검색, 근거 후보 반환
- `assess_claim(claim, news_results)` — 확인/반박/미보도 + 근거 링크
- `send_discord(message)` — 웹훅으로 다이제스트 전송

트위터(X)는 2026년 기준 무료 읽기 API가 없으므로(종량제·유료),
**처음에는 구현하지 않는다.** 소스 계층을 추상화해두어 나중에
어댑터만 추가하면 붙도록 설계할 것.

## 단계별 진행 (이 순서대로, 한 단계씩)

각 단계가 끝나면 멈추고 내가 직접 동작을 확인한 뒤 다음 단계로 넘어간다.
한 번에 전부 만들지 말 것.

1. **Discord 웹훅 전송** — `send_discord`만 만들어 한 줄 메시지 전송 성공.
2. **Reddit 수집** — `get_reddit_posts`로 새 글을 가져와 그대로 Discord로 전송.
3. **MCP 서버화** — 1·2를 FastMCP 도구로 등록. Claude Desktop을 클라이언트로
   붙여서 대화형("오늘 새 글 정리해줘")으로 동작 확인.
4. **교차검증** — `extract_claims` + `search_news` + `assess_claim` 추가.
   여기가 핵심 NLP 부분.
5. **자동 실행** — 에이전트 루프를 cron/스케줄러로 매일 아침 1회 실행.

## 코딩 규칙

- 한 단계 = 작은 커밋. 큰 변경을 한 번에 몰지 말 것.
- 모든 외부 호출(Reddit, 뉴스, Discord)은 함수로 분리하고 에러 처리.
- 비밀값을 코드에 하드코딩하지 말 것. `.env` + 환경변수만 사용.
- 같은 글/claim 재조회로 인한 중복 비용·중복 알림을 막기 위해
  처리한 글 id를 로컬에 캐싱(예: SQLite 또는 JSON)할 것.
- 주석과 커밋 메시지는 한국어로.
