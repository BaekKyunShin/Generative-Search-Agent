# Generative Search Agent (MVP)

## 개요
Generative Search Agent는 사용자 질문에 대해 30초 이내에 근거가 명확한 답변을 생성하기 위한 MVP입니다. 플래너가 질의를 분석해 검색 전략을 결정하고, fs/web 리트리버가 근거를 수집하며, 생성기는 문장별 인용과 trace 로그를 포함한 응답을 제공합니다. 평가 스크립트는 nDCG/Recall/Latency 지표로 품질과 속도를 검증합니다.

## 요구사항
- Python 3.11+
- Poetry

## 설치
```bash
poetry install
# (선택) 가상환경 진입
poetry shell
```

## 환경 변수 설정
`.env.example`을 참고해 `.env`를 작성하세요. `.env`는 절대 커밋하지 말고, `index/` 역시 산출물이므로 버전 관리에서 제외하세요.

| 키 | 설명 |
| --- | --- |
| SEARCH_API_KEY | 웹 검색 API 키(실제 서비스 연동 시 필요) |
| SEARCH_API_ENDPOINT | 웹 검색 API 엔드포인트 URL |
| EMBEDDING_MODEL | sentence-transformers 임베딩 모델 이름 |
| LLM_MODEL | 생성 모델 식별자(벤더 독립 인터페이스) |
| OPENAI_API_KEY | OpenAI 등 LLM 제공자 키(선택) |
| INDEX_DIR | 로컬 인덱스 저장 경로(기본 `./index`) |

## 로컬 인덱스 빌드
문서를 `data/`에 추가한 뒤 아래 명령으로 인덱스를 생성합니다.
```bash
poetry run python -m agent.tools.fs_search --build ./data --out ./index
```
자료가 없다면 테스트용 파일을 만들어 주세요.
```bash
echo "Sample note for indexing." > data/sample.md
```

## 질의 실행
CLI로 질문을 실행하고 trace JSON을 확인할 수 있습니다.
```bash
poetry run python -m agent.cli "샘플 질문" --trace
```
trace 예시:
```json
{
  "plan": ["fs_search", "summarize", "generate"],
  "tool_calls": [{"tool": "fs_search", "hits": 1}],
  "hits": {"fs_search": 1}
}
```

## 평가
```bash
poetry run python -m eval.evaluate --q ./eval/questions.sample.jsonl
```
콘솔에는 nDCG@5, Recall@10, Latency P50, Latency P95가 출력되고, 결과는 `./eval/results/metrics.json`, `summary.json`, `metrics.csv`에 저장됩니다.

## Definition of Done (요약)
- 문장별 근거 매핑률 ≥ 0.9
- nDCG@5 ≥ 0.75
- P95 응답 지연 ≤ 30초
- README 및 `eval/` 스크립트를 통한 재현 가능한 문서화

## 한계 및 주의사항
- 현재 웹 검색은 스텁이며 실제 API 연동이 필요합니다.
- LLM/임베딩 어댑터는 자리표시자 상태이므로 응답이 단순 요약으로 제한됩니다.
- API 키 등 민감 정보는 `.env`로만 관리하고 Git에 올리지 마세요.
- 외부 자료 사용 시 라이선스와 개인정보 보호 규정을 준수하세요.

## 트러블슈팅
- **Chromadb/임베딩 미설치**: `poetry install`로 의존성을 다시 설치하세요.
- **인덱스 디렉터리 권한 오류**: `INDEX_DIR` 경로에 쓰기 권한이 있는지 확인하세요.
- **데이터 없음**: `data/`에 문서를 추가하거나 샘플 md 파일을 생성하세요.
- **Windows 경로 문제**: 경로 구분 오류가 발생하면 `/` 형식을 사용하거나 WSL 실행을 고려하세요.

## 라이선스 및 크레딧
- 라이선스: MIT (필요 시 업데이트)
- 개발: Generative Search Agent 팀
