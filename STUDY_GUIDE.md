# 📚 crosscheck 학습 가이드

> 주니어 개발자가 이 프로젝트에서 **꼭 자기 것으로 만들어야 할 것**만 골라 정리한 문서.
> 단순히 "무슨 코드인지"가 아니라, **"왜 이렇게 짰는지 / 다음 프로젝트에 어떻게 써먹을지"** 에 집중합니다.

---

## 0. 한 줄 요약

> Reddit 글의 **주장**을 신뢰 뉴스와 **교차검증**해서 매일 아침 Discord로 보내는 자동화.
> LLM을 쓰지만 **"진짜/가짜를 판정하지 않고, 근거만 모아주는"** 절제된 설계가 핵심.

---

## 1. 이 프로젝트에서 얻어가야 할 5가지 (가장 중요)

여기만 제대로 이해해도 이 프로젝트의 80%를 가져가는 겁니다.

| # | 배울 것 | 한 문장 |
|---|---------|---------|
| ① | **계층 분리 (core / server / driver)** | 비즈니스 로직과 "실행 방법"을 절대 섞지 마라 |
| ② | **AI에게 적절한 한계를 긋는 설계** | "판정하지 마, 근거만 가져와" — 프롬프트 **+ 코드**로 이중 강제 |
| ③ | **외부 호출은 죽을 수 있다고 가정** | 타임아웃·재시도·격리(하나 실패가 전체를 죽이지 않게) |
| ④ | **구조화된 LLM 출력** | 자유 텍스트 대신 Pydantic 스키마로 받아라 |
| ⑤ | **멱등성과 비용 관리** | 캐시로 "이미 한 일"을 다시 안 하게 (중복 알림·중복 과금 방지) |

---

## 2. 핵심 멘탈 모델 — "왜 파일이 이렇게 나뉘어 있나?"

처음 보면 `core/`, `server.py`, `daily_run.py`가 헷갈립니다. 이게 **이 프로젝트에서 제일 중요한 교훈**이에요.

```
                       ┌─ server.py     (대화형: Claude Desktop이 도구를 호출)
core/ (순수 로직) ──────┤
                       └─ daily_run.py  (자동: cron이 매일 호출)
```

### 왜 이렇게 나눴나?

> **"MCP 서버는 스스로 실행되지 않는다."**

MCP 서버는 **수동적**입니다. 누군가(Claude Desktop)가 도구를 불러줘야만 동작해요.
그래서 "매일 아침 자동 실행"은 서버가 할 수 없습니다. **별도의 드라이버**(`daily_run.py`)가 필요하죠.

만약 로직을 `server.py` 안에 다 넣었다면?
→ 자동 실행을 만들 때 똑같은 로직을 또 짜야 합니다. (중복!)

그래서 **진짜 일하는 코드는 전부 `core/`에 두고**, `server.py`와 `daily_run.py`는
core를 **얇게 호출만** 합니다.

### 💡 가져갈 원칙
> **"무엇을 하는가(로직)"와 "어떻게 불리는가(진입점)"를 분리하라.**
> 이러면 같은 로직을 CLI로도, 웹 API로도, cron으로도, 챗봇으로도 재사용할 수 있다.

이건 MCP만의 얘기가 아니라 **모든 백엔드 설계의 기본**입니다.
(예: Django의 `views`에 로직 다 넣지 말고 `services/`로 빼라는 것과 같은 얘기)

---

## 3. 코드로 배우는 패턴 7선

### 패턴 1. 비밀값은 절대 하드코딩하지 않는다 — `core/config.py`

```python
def get_required(key: str) -> str:
    """필수 환경변수를 읽는다. 없거나 비어 있으면 명확한 에러를 던진다."""
    value = os.getenv(key, "").strip()
    if not value:
        raise RuntimeError(
            f"환경변수 {key} 가 설정되지 않았습니다. "
            f".env.example 을 복사해 .env 를 만들고 값을 채워주세요."
        )
    return value
```

**배울 점:**
- API 키 같은 비밀값은 코드가 아니라 `.env`(환경변수)에서만 읽는다. → `.env`는 `.gitignore`로 커밋 금지, `.env.example`만 공유.
- **단순히 읽지 않고, 없을 때 "어떻게 고치는지"까지 알려주는 에러**를 던진다. ← 이게 프로처럼 보이는 디테일.

> 🔑 **내 것으로:** 설정/비밀값 읽는 함수는 프로젝트 첫날에 만들어라. 나중에 키가 하나라도 빠지면 친절한 에러 하나로 디버깅 시간이 확 준다.

---

### 패턴 2. 외부 호출엔 타임아웃 + 지수 백오프 재시도 — `core/discord.py`

```python
for attempt in range(1, _MAX_RETRIES + 1):
    try:
        response = httpx.post(url, json={"content": text}, timeout=_TIMEOUT)
        response.raise_for_status()
        return                                    # 성공하면 끝
    except httpx.HTTPStatusError as exc:
        status = exc.response.status_code
        # 4xx(요청 자체가 잘못됨)는 재시도해도 소용없으니 즉시 실패
        if 400 <= status < 500 and status != 429:
            raise RuntimeError(...) from exc
        last_error = exc
    except httpx.HTTPError as exc:
        last_error = exc

    if attempt < _MAX_RETRIES:
        wait = _BACKOFF_BASE * (2 ** (attempt - 1))   # 1초 → 2초 → 4초
        time.sleep(wait)
```

**배울 점 (네트워크 코드의 정석):**
1. **타임아웃 필수** — 없으면 상대 서버가 안 죽고 매달려 있을 때 내 프로그램도 영원히 멈춘다.
2. **지수 백오프** — 재시도 간격을 1→2→4초로 늘린다. 바로 다시 때리면 상대 서버에 더 부담.
3. **재시도해도 소용없는 건 구분** — `4xx`(내 요청이 틀림)는 재시도 무의미 → 즉시 실패. `429`(과다 요청)/`5xx`(서버 문제)만 재시도.

> 🔑 **내 것으로:** "외부에 나가는 호출(HTTP, DB, 큐...)은 언젠가 반드시 실패한다"를 기본값으로 생각하라. 성공 경로만 짜는 건 초보, 실패 경로까지 짜는 게 실무.

---

### 패턴 3. 하나가 실패해도 전체가 죽지 않게 — `daily_run.py`

```python
for post in posts:
    try:
        digest = crosscheck_post(post, max_claims=args.max_claims)
    except Exception as exc:
        logger.warning("교차검증 실패(글 %s): %s — 건너뜀", post.id, exc)
        continue          # ← 이 글만 건너뛰고 다음 글 계속
```

**배울 점:**
- 글 100개를 처리하다 50번째에서 에러나면? → **그 글만 건너뛰고 나머지 50개는 계속** 처리해야 한다.
- `try/except`를 **반복문 안**에 둬서 실패를 격리한다.
- 그리고 **실패한 건 캐시에 기록하지 않는다** → 다음 실행에 자연스럽게 재시도됨.

> 🔑 **내 것으로:** 배치 처리(여러 건을 도는 작업)에서 에러 격리는 거의 항상 필요하다. "전부 성공 아니면 전부 실패"는 대부분 잘못된 설계.

---

### 패턴 4. LLM 출력을 구조화해서 받기 — `core/claims.py`, `core/assess.py`

```python
class Assessment(BaseModel):
    verdict: Verdict                  # 4종 중 하나만 (Literal로 강제)
    confidence: int = Field(ge=0, le=100)
    source_idxs: list[int]            # 근거가 된 기사 번호
    reasoning: str

response = client.messages.parse(
    model=MODEL,
    system=_SYSTEM,
    messages=[{"role": "user", "content": user}],
    output_format=Assessment,         # ← 이 스키마대로 받겠다
)
result = response.parsed_output       # 이미 검증된 Assessment 객체
```

**배울 점:**
- LLM에게 "알아서 잘 써줘"라고 자유 텍스트를 받으면 → 파싱 지옥 + 형식이 매번 다름.
- **Pydantic 스키마로 출력 형식을 못 박으면** → 타입 보장 + 자동 검증 + 코드에서 바로 사용 가능.
- `Verdict = Literal["corroborated", "contradicted", "uncovered", "insufficient"]` → **모델이 멋대로 다른 단어를 못 쓰게** 한다.

> 🔑 **내 것으로:** LLM을 코드에 붙일 때 "텍스트 받아서 정규식으로 파싱"은 최후의 수단. 구조화 출력(structured output)을 먼저 떠올려라.

---

### 패턴 5. ★ AI의 환각을 코드로 막기 — `core/assess.py` (이 프로젝트의 정수)

프롬프트로만 "근거 없이 단정하지 마"라고 하면 LLM이 가끔 어긴다. 그래서 **코드로 한 번 더 강제**한다:

```python
# 근거 규칙 강제: 근거 없는 corroborated/contradicted는 허용하지 않는다.
valid_idxs = [i for i in result.source_idxs if 1 <= i <= len(news_results)]
if result.verdict in ("corroborated", "contradicted") and not valid_idxs:
    logger.warning("근거 없는 %s → uncovered로 강등", result.verdict)
    result.verdict = "uncovered"           # 근거 없으면 "확인됨"을 "미보도"로 강등
    result.confidence = min(result.confidence, 20)
```

**배울 점 (가장 중요한 설계 철학):**
- LLM은 그럴듯한 거짓말(환각)을 한다. "5개 기사가 확인해준다"면서 실제론 기사를 안 댄다.
- 프롬프트 지침은 **부탁**일 뿐 보장이 아니다.
- **코드에서 검증 가능한 규칙은 코드로 강제**한다: "근거(기사 번호)가 없으면 '확인됨' 판정을 무효화한다."
- 즉 **신뢰할 수 없는 부분(LLM)과 신뢰할 수 있는 부분(내 코드)의 경계를 명확히** 한다.

> 🔑 **내 것으로:** AI를 제품에 넣을 때 "AI가 거짓말하면 어떻게 막지?"를 항상 설계에 포함하라.
> 검증 가능한 것(숫자 범위, 존재 여부, 형식)은 코드가 막고, AI는 못 미더운 일만 시켜라.

비슷한 강제가 `search_news`에도 있다 — 신뢰 소스 여부를 **LLM 판단에 맡기지 않고** 코드가 URL 도메인으로 직접 판정:

```python
for r in results:
    r.trusted = _is_trusted(r.url)    # LLM이 아니라 우리 코드가 도메인으로 판정
```

---

### 패턴 6. 멱등성(idempotency) — 같은 일을 두 번 하지 않기 — `core/cache.py`

```python
def seen_ids(self) -> set[str]:
    """기록된 모든 글 id 집합 (exclude_ids 로 전달용)."""
    ...

def mark_seen(self, post_id: str, subreddit: str) -> None:
    self.conn.execute(
        "INSERT OR IGNORE INTO seen_posts ...",   # 이미 있으면 무시
    )
```

사용하는 쪽:
```python
posts = get_reddit_posts_rss(SUBREDDITS, exclude_ids=cache.seen_ids())  # 본 글 빼고 가져옴
...
cache.mark_seen(post.id, post.subreddit)   # 처리한 글 기록
```

**배울 점:**
- 매일 실행되는 자동화는 **"이미 처리한 걸 또 처리"**하면 안 된다 → 중복 알림 + 중복 LLM 비용.
- 처리한 id를 SQLite에 저장하고, 다음번엔 그걸 제외하고 가져온다.
- `INSERT OR IGNORE` → 중복 키여도 에러 안 나고 조용히 무시 (멱등).

> 🔑 **내 것으로:** "이 작업을 두 번 실행하면 무슨 일이 일어나지?"를 늘 자문하라. 두 번 해도 결과가 같아야(멱등) 안전한 자동화다.

---

### 패턴 7. 어댑터로 교체 가능하게 — `reddit.py` ↔ `reddit_rss.py`

같은 `RedditPost`를 돌려주는 두 구현이 있다:
- `reddit.py` — PRAW (API 키 필요, 점수 등 풍부)
- `reddit_rss.py` — 공개 RSS (키 불필요)

```python
# reddit_rss.py 주석:
# get_reddit_posts(PRAW)와 동일한 RedditPost 리스트를 돌려주므로 교체 가능하다.
```

**배울 점:**
- 데이터 소스를 **같은 출력 형식(RedditPost)**으로 추상화해두면, 구현을 통째로 갈아끼울 수 있다.
- 실제로 이 프로젝트는 "API 키 발급이 번거로워서" PRAW → RSS로 갈아탔다. 그래도 `daily_run.py`는 거의 안 바뀜.
- 나중에 트위터(X)를 붙일 때도 같은 형식의 어댑터만 추가하면 된다.

> 🔑 **내 것으로:** 외부 의존성(API, DB, 결제사...)은 "내 표준 형식"으로 감싸라. 그래야 벤더를 바꿔도 내 핵심 코드가 안 흔들린다.

---

## 4. 비용 의식 (LLM 시대의 필수 감각)

LLM 호출은 **돈**이다. 이 프로젝트가 비용을 줄이는 방법들:

| 기법 | 코드 위치 | 효과 |
|------|-----------|------|
| 본 글 제외 | `exclude_ids=cache.seen_ids()` | 같은 글 재검증 안 함 |
| 글 수 상한 | `posts[: args.max_posts]` | 한 번에 최대 5건만 |
| 주장 수 상한 | `extract_claims(text)[:max_claims]` | 글당 최대 3개 주장만 |
| 빈 결과 조기 종료 | 주장 없으면 `search/assess` 호출 생략 | 불필요한 호출 차단 |
| 근거 없으면 호출 생략 | `assess_claim`에서 기사 0건이면 LLM 안 부름 | 의미 없는 호출 차단 |

> 🔑 **내 것으로:** "이 LLM 호출이 정말 필요한가?"를 매번 물어라. 미리 거를 수 있는 건 코드로 걸러서 호출 자체를 줄여라.

---

## 5. 추천 학습 순서 (이 순서로 코드를 읽어라)

처음부터 다 보면 길을 잃는다. **데이터가 흐르는 순서**대로 읽어라:

1. **`core/config.py`** — 가장 작고 독립적. 설정 읽기.
2. **`core/discord.py`** — 외부 호출 1개. 재시도 패턴 익히기.
3. **`core/reddit_rss.py`** — 데이터 수집. 파싱 + 에러 격리.
4. **`core/claims.py` → `core/news.py` → `core/assess.py`** — LLM 3종 세트 (추출→검색→판정).
5. **`core/pipeline.py`** — 위 함수들을 어떻게 조립하는지.
6. **`daily_run.py`** — 전체를 cron용으로 묶는 진입점.
7. **`server.py`** — 같은 core를 MCP 도구로 노출 (대화형).
8. **`core/cache.py`** — 곳곳에서 쓰이는 멱등성 장치.

각 파일 맨 위 **docstring을 먼저 읽어라.** 이 프로젝트는 "왜 이렇게 했는지"를 docstring에 잘 적어놨다 (좋은 습관!).

---

## 6. 스스로 점검하는 질문 (이해했는지 테스트)

답이 막히면 해당 파일을 다시 보세요.

1. `server.py`는 왜 매일 아침 자동으로 못 돌까? 그럼 누가 돌리나?
2. LLM이 "확인됨"이라고 했는데 근거 기사를 안 댔다. 코드는 이걸 어떻게 처리하나?
3. Discord 전송이 `429`(too many requests)를 받으면? `400`(bad request)을 받으면? 각각 어떻게 다르게 동작하나?
4. 어제 처리한 Reddit 글이 오늘 또 피드에 보인다. 왜 다시 안 보내지나?
5. `reddit.py`(PRAW)를 `reddit_rss.py`로 바꿔도 `daily_run.py`가 거의 안 바뀐 이유는?
6. 글 5개 중 3번째에서 LLM이 에러를 낸다. 4·5번째 글은 어떻게 되나?
7. LLM 호출 비용을 줄이는 장치를 3개 이상 말해보라.

---

## 7. 면접/포트폴리오에서 말할 거리 (이렇게 설명하면 좋다)

- *"AI를 제품에 넣을 때 **환각을 코드 레벨에서 방어**했습니다. 근거(기사 인덱스)가 없으면 '확인됨' 판정을 코드가 '미보도'로 강등시켜, LLM 출력을 그대로 신뢰하지 않게 설계했습니다."*
- *"비즈니스 로직을 `core/`로 분리하고, **대화형(MCP 서버)과 자동(cron) 두 진입점이 같은 로직을 재사용**하도록 만들었습니다."*
- *"매일 도는 자동화라 **멱등성**이 중요해서, 처리한 글을 SQLite에 기록해 중복 알림과 중복 LLM 비용을 막았습니다."*
- *"모든 외부 호출에 **타임아웃 + 지수 백오프 재시도**를 넣고, 배치 중 한 건 실패가 전체를 죽이지 않도록 **에러를 격리**했습니다."*
- *"제품 원칙으로 **'진위를 판정하지 않는다'**를 정하고, 이를 프롬프트와 코드 양쪽에서 강제했습니다. AI의 한계를 인정하는 설계입니다."*

---

## 8. 다음 단계로 직접 해보기 (실력 굳히기)

읽기만으론 안 는다. 이 중 하나를 직접 고쳐보세요:

- [ ] `assess_claim` 결과를 `cache.record_assessment()`로 **실제 저장**해보기 (지금 테이블은 있는데 안 채워짐 → `daily_run.py`에 한 줄 추가).
- [ ] 새 데이터 소스 어댑터 만들기: `hackernews.py`가 `RedditPost`와 같은 형식을 돌려주게.
- [ ] `score`(추천 수) 임계값으로 저품질 글을 거르는 필터 추가 (비용 절감).
- [ ] 단위 테스트 작성: `_is_trusted("https://www.reuters.com/...")`가 `True`인지 등.
- [ ] verdict별 색상으로 Discord **임베드(embed)** 포맷 적용 (지금은 텍스트만).

---

## 한 줄로 남기는 핵심

> **"AI를 믿되, 검증 가능한 건 코드로 강제하라. 로직과 실행을 분리하라. 외부는 언제든 실패한다고 가정하라."**

이 세 문장이 이 프로젝트가 너에게 주는 가장 큰 선물이다. 🎁
