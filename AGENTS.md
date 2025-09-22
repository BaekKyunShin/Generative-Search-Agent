# 생성형 AI 검색 에이전트 (MVP) · 프로젝트 운영 규약

본 문서는 Codex CLI와 Cursor(IDE) 에이전트를 대상으로 하는 **프로젝트 규칙·목표·컨벤션의 단일 출처(Single Source of Truth)**입니다. 에이전트는 아래 규약을 **항상 우선**하여 따릅니다.

---

## 0) 미션(단문)

**목표:** 사용자 질문에 대해 **30초 이내**에 **근거가 명확한 답변**을 제공하는 생성형 AI 검색 에이전트(MVP)를 구현한다. 모든 답변은 **출처 인용**을 포함하며, 필요 시 **웹/로컬** 근거를 검색·재랭킹·요약하여 생성한다.

---

## 1) 범위(스코프)

* **필수 컴포넌트**

  1. **Planner(플래너)**: 질의 분석, 도구 선택, 다단계 탐색 계획.
  2. **Retriever(리트리버)**: 로컬 인덱스(BM25/벡터)와 웹 검색에서 Top-K 근거 수집.
  3. **Reader/Generator(생성기)**: 근거 기반 생성(grounded generation) + **문장별 인용**.
  4. **Tools**: `fs_search`(로컬 PDF/MD/HTML), `web_search`(웹 검색 API), `calculator`(선택).
  5. **Eval**: IR 지표(nDCG\@5, Recall\@10) + Fact/groundedness 수동평가(샘플).
* **비범위(Out-of-scope)**: 거대 크롤러 구축, 대규모 분산 인덱싱, UI 프론트엔드. (CLI 우선)

---

## 2) 성공 기준(Definition of Done)

* **정확·근거성**: 샘플 질의 **10개 세트**에 대해 **문장별 근거 매핑률 ≥ 0.9**, **nDCG\@5 ≥ 0.75**.
* **속도**: 응답 **P95 지연 ≤ 30s**.
* **재현·문서화**: `README.md`에 실행법, 환경변수, 한계, 평가법이 **정리되어 있어야 함**. `eval/` 스크립트로 **오프라인 평가가 재현 가능**해야 함.

---

## 3) 리포 구조(권장)

```
generative-search-agent/
  ├─ README.md
  ├─ pyproject.toml            # 또는 requirements.txt
  ├─ .env.example              # API 키 자리표시자
  ├─ data/                     # 로컬 문서(lec pdf, 논문, md)
  ├─ index/                    # 벡터/색인 저장소(Chroma/FAISS 등)
  ├─ agent/
  │   ├─ __init__.py
  │   ├─ cli.py                # 진입점: `python -m agent.cli "질문"`
  │   ├─ planner.py            # 질의 분류·플랜 생성
  │   ├─ rag.py                # RAG 파이프라인(생성기·인용)
  │   ├─ tools/
  │   │   ├─ fs_search.py      # 로컬 인덱싱·검색
  │   │   └─ web_search.py     # 웹 검색 API 어댑터
  │   └─ utils/
  │       ├─ chunk.py          # 청킹 규칙
  │       └─ citations.py      # 인용 포맷·검증
  └─ eval/
      ├─ questions.sample.jsonl
      └─ evaluate.py           # nDCG/Recall, groundedness 샘플링
```

---

## 4) 기술 선택 & 규칙

* **언어**: Python 3.11+
* **패키징**: `pyproject.toml` (Poetry 사용)
* **의존성(초안)**: `python-dotenv`, `pydantic`, `requests`, `tqdm`, `pymupdf`, `chromadb`, `sentence-transformers`
* **LLM/임베딩**: 벤더 독립적 인터페이스(어댑터 패턴) — 키는 `.env`로만 주입.
* **로깅**: 표준 로깅 + `--trace` 모드에서 계획·도구 호출·근거 수를 JSON으로 출력.
* **테스트**: 최소 smoke 테스트(`pytest`) + eval 재현성 보장.
* **형식**: Black/ruff로 포맷·린트, 타입힌트 엄격(`mypy --strict` 권장).

---

## 5) 인용(출처) 정책

* **생성된 모든 검증 가능한 내용**(수치·날짜·정의·원인/결과·인용 등)은 가능한 한 **문장 단위로 출처**를 달 것.
* 인용 객체 스키마(예):

```json
{
  "id": 1,
  "title": "문서 제목",
  "source": "파일 경로 혹은 URL",
  "loc": "p.12" ,
  "score": 0.87
}
```

* **"검증 가능한 내용"의 범위**

  * *포함*: 통계·수치, 날짜·연표, 사건·사실 관계(원인/결과), 특정 인물·지명·기관 정보, 정의·규정·정책·가격, 인용·직접 발언 요지.
  * *제외*: 사용자의 의견/선호, 일반적 조언(주관적 판단), 프로젝트 내부 규칙 설명 등 **검증 불필요한 주관적 서술**. (단, 숫자·사실을 포함하면 검증 가능한 내용으로 간주)
* 답변 출력 예: 본문 → 하단에 `[1][2]` 식 번호 인용 리스트.
* **규칙**: 인용이 붙지 않는 문장은 생성하지 않도록 프롬프트에서 **강제**하고, 인용 누락 시 **재생성**한다.

---

## 6) 플래너 규칙(초안)

1. 질의 유형 태깅: {정의형, 절차형, 비교형, 최신성 필요, 수치형, 다단계}
2. 최신성·정책·가격 키워드 감지 시 `web_search` 단계를 반드시 포함.
3. 로컬 자료 우선(`fs_search`) 후 **근거 부족 시** 웹 보강(에이전틱 루프 허용).
4. Top-K(기본 8) → 압축요약 → 생성기로 전달.
5. **근거 부족/충돌**이 감지되면 추가 탐색 단계를 **재삽입**하여 재시도.

---

## 7) 리트리버 규칙(초안)

* **로컬**: PDF/MD/HTML을 800\~1200자 청킹, 중첩 15\~20%.

  * 임베딩: `sentence-transformers`(ko 지원 모델) 또는 호환 임베딩 API.
  * 인덱스: Chroma(기본). 필요 시 FAISS 교체 가능(어댑터화).
* **웹**: 검색 API 어댑터로 제목/요약/URL/스니펫/시간 포함.
* **재랭킹**: 초기 dense Top-K 후 Cross-Encoder 재랭킹(선택).
* **품질 규칙**: 중복 제거, 도메인 다양성 확보, **발행/수정 시각 가중치**로 최신성 반영 권장.

---

## 8) 생성기(LLM) 규칙(초안)

* **프롬프트 원칙**: “근거 없는 생성 금지”, “확률적 표현 사용(가능성/추정)”, “인용 우선”.
* **출력 포맷**: 본문 → 인용 → (옵션) Trace.
* **토큰 예산**: 근거 컨텍스트를 우선. 장문은 요약 후 포함.
* **검증 규칙**: 인용이 없거나 근거가 불충분한 문장은 **재생성** 요구.

---

## 9) 평가(Eval) 기준

* **IR**: nDCG\@5, Recall\@10 (오프라인)
* **사실성**: Groundedness\@sent(문장-근거 매핑율) 수동 샘플 평가
* **지연**: P50/P95 latency, 도구 호출 횟수
* `eval/evaluate.py`로 일괄 측정 및 리포트 생성. (예: `python -m eval.evaluate --q ./eval/questions.sample.jsonl`)

---

## 10) 보안·안전(Guardrails)

* 비밀키/토큰은 **절대 커밋 금지**. `.env`만 사용하고 `.env.example` 제공.
* 파괴적 작업(파일 삭제/대규모 치환)은 **사전 승인 필요**.
* 기본 **Read-only 모드**에서 계획 제안 → 승인 후 실행.
* 개인·민감정보 처리 금지. 라이선스 준수(인용/요약 범위).

---

## 11) Codex CLI · 작업 방식

* **권한 모드**: 기본 Read-only → 승인 기반 Write/Execute.
* **권장 플로우**: `/plan`으로 단계 제안 → `/approvals` 확인 → 실행.
* **원샷 태스크**는 본 문서 규칙을 전제. 불명확 시 질문을 선호.
* **산출물**: 모든 변경은 커밋 단위로, 메시지 규칙(§13) 준수.

---

## 12) Cursor(IDE) · 작업 방식

* 에디터에서 변경 diff를 사용자에게 제시하고, 테스트·실행 결과를 첨부.
* 짧은 루프(실행→오류→수정)를 선호. MCP(filesystem/web 등) 연동 허용.

---

## 13) 커밋·변경 컨벤션

* **커밋 메시지**: `type(scope): 요약` — 요약은 **한글로 작성**

  * type 예: feat, fix, refactor, docs, test, chore
  * 예시:

    * `feat(rag): 문장별 인용과 trace 로그 추가`
    * `fix(fs_search): PDF 텍스트 인코딩 오류 처리`
    * `refactor(planner): 질의 유형 태깅 로직 단순화`
    * `docs(readme): 설치/평가 절차 보완`
    * `test(eval): nDCG 계산 유닛테스트 추가`
* **변경 체크리스트(셀프 리뷰용)**:

  * [ ] 테스트·eval 통과 여부 (로컬)
  * [ ] 포맷/린트/타입체크 통과(Black/Ruff/mypy)
  * [ ] 보안 항목(비밀키 미포함, 로그에 키 노출 없음)
  * [ ] 성능 변화 요약(지연/정확도) 및 영향 분석(Top-K/모델 변경 등)
  * [ ] 사용자 문서 업데이트(README, 실행/평가 방법, 환경변수)
  * [ ] 변경 범위와 역호환성(호출 인터페이스·파일 포맷) 명시
  * [ ] 데이터/라이선스 적합성(인용/요약 범위 준수)
  * [ ] (선택) 변경 전후 스크린샷·로그 요약 저장

---

## 14) 환경변수(.env.example)

```
# 웹 검색 API
SEARCH_API_KEY=
SEARCH_API_ENDPOINT=

# 임베딩/LLM
EMBEDDING_MODEL=
LLM_MODEL=
OPENAI_API_KEY=

# 인덱스 저장 경로
INDEX_DIR=./index
```

* 실제 키는 **.env**에만 넣고, 저장소에는 커밋하지 않는다.
* pydantic `Settings`로 로드·검증하여 누락/오타를 초기 실행 시에 바로 발견한다.

---

## 15) 실행 예시 (Poetry 기준)

```
# 설치
poetry install

# (선택) 가상환경 진입
poetry shell

# 로컬 인덱스 빌드 (예: fs_search 초기화 스크립트가 있을 경우)
poetry run python -m agent.tools.fs_search --build ./data --out ./index

# 질의 응답 (콘솔)
poetry run python -m agent.cli "BM25와 dense retriever를 통합하는 전략은?"

# 평가 (nDCG/Recall, 지연 등)
poetry run python -m eval.evaluate --q ./eval/questions.sample.jsonl
```

* Windows PowerShell에서도 동일 명령 사용 가능. 셸을 쓰지 않으려면 `poetry run` 형태로 실행.

---

## 16) 작업 요청 템플릿(원샷; Codex CLI용)

> **지시:** 본 AGENTS.md를 준수하여, `generative-search-agent/` 리포를 §3 구조대로 생성·정리하라. §6\~§8 규칙을 반영해 RAG 파이프라인을 구성하며, `fs_search`는 **Chroma + sentence-transformers**, `web_search`는 **스텁**으로 구현한다. `rag.py`는 **문장별 인용 출력**을 지원해야 한다. `eval/`에는 **nDCG\@5/Recall\@10** 측정 스크립트를 추가하고, `README.md`에는 **Poetry 설치·실행·평가 절차**와 **한계**를 정리하라. 모든 변경은 **커밋 단위**로 수행하고, 커밋 메시지는 §13 규칙을 따른다.

---

## 17) 로드맵(간단)

* **v0.1**: 스켈레톤 + 로컬 인덱스 + 웹 스텁 + 문장별 인용(현재 단계)
* **v0.2**: 재랭킹(Cross-Encoder) 추가, 평가 자동화 보강, trace 로그 정돈
* **v0.3**: Agentic 루프(근거 부족 시 재탐색)와 품질 리포트 도입
* **v1.0**: 웹 검색 실서비스 API 연동, 캐시·최신성 가중치 최적화, 데모 스크립트

---

## 18) 용어(Glossary)

* **Groundedness\@sent**: 생성 문장과 인용 출처의 정합성(문장-근거 매핑률).
* **nDCG\@K**: 이상적인 정렬 대비 검색 랭킹 품질(정규화된 DCG).
* **Recall\@K**: 정답(유효 근거)이 상위 K에 포함될 비율.
* **Agentic RAG**: 도구 사용·재탐색·검증 루프를 포함하는 RAG 확장.
* **Top-K**: 검색 상위 K개 결과. 품질·지연을 함께 좌우하는 핵심 하이퍼파라미터.

---

> 본 문서는 프로젝트 진행 중 업데이트될 수 있으며, 모든 에이전트는 최신 버전을 기준으로 동작한다.
