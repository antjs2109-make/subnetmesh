# SubnetMesh — Bittensor 멀티 서브넷 AI 에이전트 라우터·검증기

> 📄 최종 제출팩 [`docs/SUBMISSION_FINAL.md`](docs/SUBMISSION_FINAL.md) · 아키텍처 [`docs/architecture.png`](docs/architecture.png) ([SVG](docs/architecture.svg)) · 게이트 로그 [`docs/VERIFY-20261225.txt`](docs/VERIFY-20261225.txt)

```bash
python3 -m subnetmesh demo
python3 -m subnetmesh serve --port 8000
python3 -m pytest -q
```

> **공모전** 2026 Bittensor Global Hackathon (Federation × HackQuest) · **트랙 3 Build with Subnets** — Multi-subnet products / Bittensor AI agents
> **마감** **2027-01-20(수) 00:59 KST** (Jan 19, 2027 11:59 PM UTC+8; 2026-12-24 재확인 — 당초 Jan 12에서 연장) · **상금 풀** $17,000 (트랙 3: $3,000, 1위 $1,500) · **요건** 오픈소스 repo + 동작 프로토타입 + 데모 영상 + 짧은 피치 (트랙 3은 테스트넷 NetUID 불필요)
> **2026-12-24 재확인**: 등록 **727+** (12-13 407+ → 727+) · 제출 마감 2027-01-20 00:59 KST · 체크포인트 #2 Working Prototype **Dec 25 15:59 UTC = 2026-12-26 00:59 KST**까지 · Phase 4 Testing/Iteration Jan 3 16:00–Jan 18 15:59 UTC · 수상 발표 Jan 23 15:59 UTC = **01-24 00:59 KST** · 트랙 3 다중 서브넷 통합 보너스 최대 +10(2개 +3/3개 +6/4개 +8/5개 이상 +10) · 심사·상금·자격 변동 없음
> **상태** 외부 RPC·지갑·TAO·API 키 없이 100% 오프라인으로 `pytest 108 passed` · `mypy 0` · `ruff 0` · `Playwright E2E 9 steps / 0 errors`가 재현되는 상태다.

SubnetMesh는 하나의 작업을 `search → reason → verify → generate`(필요 시 `score`) 단계로 쪼개고, **8개 Bittensor 서브넷(24개 모델링 마이너)** 위에서 지연·비용·신뢰도·품질 점수로 동적으로 라우팅하며, **서로 다른 서브넷의 교차 검증(합의·이상치 격리)**과 **해시 체인 provenance ledger**로 모든 판단 근거를 남기는 풀스택 웹앱 + CLI다.

| 대시보드 — 적대적 시나리오에서 오염된 SN64 응답이 SN53 합의로 교체됨 |
|---|
| ![Adversarial run](docs/screenshots/04-adversarial-run.png) |

---

## 1. 왜 필요한가

- Bittensor 트랙 3의 핵심은 **여러 서브넷을 하나의 신뢰 가능한 워크플로로 엮는 것**이다. 그런데 서브넷마다 품질·지연·비용·가용성이 다르고, 마이너 한 곳이 잘못된 답을 주거나 서브넷 하나가 죽으면 중앙 API를 쓰던 방식처럼 단일 장애점이 생긴다.
- 기존 LLM 라우터(OpenRouter 등)는 중앙 모델 목록만 다룬다. Bittensor에서는 **서브넷 다양성 기반 교차 검증**, **실패 시 폴백/서킷 브레이커**, **어느 서브넷이 왜 선택됐는지에 대한 검증 가능한 기록**이 필요하다.
- SubnetMesh는 이 세 가지를 라이브러리·CLI·REST API·웹 콘솔 하나로 제공한다.

## 2. 무엇을 만들었나

```
Agent task ──▶ Planner ──▶ Router ──▶ Adapter ──▶ Verifier ──▶ Provenance ledger
                 │            │           │            │              │
          capability steps  quality/    8 subnets    distinct        hash-chained
          (search, score,   reliability/ (24 miners)  subnet quorum   JSON records
           reason, verify,  latency/cost  simulator   + tie-break
           generate)        + trust +    or live     + outlier/dissent
                            circuit      adapter     trust updates
                            breaker
```

1. **Planner** (`subnetmesh/planner.py`) — 작업 키워드(영/한)로 `search`·`score` 단계 포함 여부를 정하고 항상 `reason → verify → generate`로 끝난다.
2. **Router** (`subnetmesh/router.py`) — 후보 `(subnet, miner)` 24개를 아래 점수로 정렬한다.

   `score = w_q · (quality × trust) + w_r · reliability_ewma + w_l · (1 − latency/1500ms) + w_c · (1 − cost/0.025τ)`

   - 기본 가중치: quality 0.50 · reliability 0.15 · latency 0.25 · cost 0.25 (웹 UI 슬라이더·API로 조절)
   - **서킷 브레이커**: 서브넷 연속 2회 실패 → 3회 라우팅 콜 동안 차단, 이후 가장 신뢰도 높은 마이너 1개만 half-open 프로브
   - **동적 신뢰도(trust)**: 이상치로 판정되면 ×0.35, 반대 의견(dissent)은 ×0.5, 합의 참여 시 +0.02~0.03. trust ≤ 0.25면 **격리(quarantine)**
   - 실패한 서브넷은 같은 단계에서 다른 마이너로 재시도하지 않고 다음 후보 서브넷으로 폴백
3. **Adapters** (`subnetmesh/adapters.py`, `simulator.py`) — `SubnetAdapter` 프로토콜로 시뮬레이터와 실전 HTTP 어댑터를 분리. `LiveHttpAdapter`는 설정으로 명시적으로 켜지 않으면 **네트워크 I/O를 전혀 하지 않는다**(`LiveAdapterDisabled`).
4. **Verifier** (`subnetmesh/verifier.py`) — 클레임 집합의 Jaccard 유사도(임계 0.40)로 **최대 합의 클리크(clique)**를 찾는다. 투표 단위는 uid가 아니라 **서브넷(netuid)**이므로 한 서브넷의 여러 마이너가 합의를 조작할 수 없다.
   - `ACCEPTED`: 원 응답이 합의 클리크와 일치하거나 호환
   - `REPLACED`: 원 응답이 다수 합의 밖 → 합의 답 채택, 원 서브넷을 outlier로 신뢰도 강등
   - `INCONCLUSIVE`: 합의 없음 → 합의가 나올 때까지 최대 2개 서브넷을 tie-break로 추가 질의 후 저신뢰로 반환
   - `UNVERIFIED`: 검증 응답 없음(검증 비활성 포함)
   - 유사도 < 0.20인 반대 의견만 "fabricated"로 간주해 신뢰도를 강등하고, 그 이상은 노이즈로 기록만 한다.
5. **Provenance ledger** (`subnetmesh/ledger.py`) — 단계마다 라우팅 후보·점수·시도·검증 체크·채택 답·정책 가중치를 담은 레코드를 append하고 `prev_hash`로 연결한다. `verify()`가 변조·재정렬·삭제를 잡아낸다.
6. **Web console** (`web/`, FastAPI) — 빌드 도구 없이 동작하는 바닐라 HTML/CSS/JS SPA: Run(파이프라인·단계별 근거·후보 점수표), Provenance ledger(체인 검증), Network(8개 서브넷 신뢰도·브레이커·마이너 통계).

### 화면

| Calm 실행 | Provenance ledger | Network 뷰 |
|---|---|---|
| ![Calm](docs/screenshots/03-calm-run.png) | ![Ledger](docs/screenshots/05-provenance-ledger.png) | ![Network](docs/screenshots/06-network-after.png) |

## 3. 통합한 서브넷 (8개 · 24개 모델링 마이너)

| NetUID | 이름 | 공개 서브넷 설명 기반 역할 | 주요 capability prior (search/reason/generate/verify/score) | 기준 지연 | 기준 비용 |
|---|---|---|---|---|---|
| 64 | Chutes | 서버리스 추론·컴퓨트 | 0.48 / 0.86 / 0.85 / 0.70 / 0.52 | 280 ms | 0.006 τ |
| 53 | engy | 검증된 프런티어 추론 | 0.52 / 0.88 / 0.82 / 0.76 / 0.60 | 380 ms | 0.012 τ |
| 4 | Targon | 컴퓨트 마켓·추론 | 0.50 / 0.90 / 0.78 / 0.72 / 0.55 | 480 ms | 0.020 τ |
| 1 | Text Prompting | 프롬프트 생성·추론 | 0.55 / 0.82 / 0.88 / 0.66 / 0.50 | 760 ms | 0.010 τ |
| 22 | Desearch | 탈중앙 검색 | 0.88 / 0.55 / 0.50 / 0.62 / 0.50 | 820 ms | 0.007 τ |
| 13 | Data Universe | 웹·소셜 데이터 수집 | 0.80 / 0.48 / 0.45 / 0.58 / 0.56 | 640 ms | 0.005 τ |
| 18 | Zeus | 예측·예보 | 0.42 / 0.55 / 0.40 / 0.66 / 0.86 | 520 ms | 0.008 τ |
| 44 | Score | 스코어링·보정 검증 | 0.46 / 0.52 / 0.40 / 0.82 / 0.88 | 420 ms | 0.006 τ |

> **중요(정직한 경계)**: 위 capability prior·지연·비용·마이너 신뢰도는 2026년 12월 공개 서브넷 디렉터리의 역할 설명을 바탕으로 한 **패턴 모델링 값**이며 실제 메타그래프 측정치가 아니다. 이 저장소는 라이브 RPC·지갑·TAO를 호출하지 않는다. `LiveHttpAdapter`가 각 서브넷 API를 JSON 계약(`POST {base_url}/invoke`)으로 연결하도록 인터페이스와 테스트가 준비돼 있고, 배포 시 설정으로 활성화한다(기본 비활성).

## 4. 실측 수치

### 4.1 벤치마크 (`python3 -m subnetmesh bench --seeds 15`, `reports/bench.md`)

15 시드 × 4개 작업 = 시나리오·정책당 60회 독립 실행(실행마다 새 런타임). 성공 기준은 평균 claim F1 ≥ 0.75이고 fabricated 클레임 채택 0건. 모든 수치는 시뮬레이터 상대 단위다.

| 시나리오 | 정책 | 완료율 | 작업 성공률 | 검증된 단계 | fabricated 채택률 | 평균 지연 | 평균 비용 | 사용 서브넷 수 |
|---|---|---|---|---|---|---|---|---|
| calm | **SubnetMesh (검증 포함)** | 100.0% | 100.0% | 100.0% | 0.0% | 3969 ms | 0.0933 τ | 5.57 |
| calm | SubnetMesh (라우팅만, 검증 off) | 100.0% | 100.0% | 0.0% | 0.0% | 1471 ms | 0.0240 τ | 2.58 |
| calm | Static best-quality | 95.0% | 95.0% | 0.0% | 0.0% | 2200 ms | 0.0420 τ | 3.47 |
| degraded | **SubnetMesh (검증 포함)** | 100.0% | 100.0% | 98.8% | 0.0% | 7292 ms | 0.0954 τ | 5.87 |
| degraded | Static best-quality | 63.3% | 63.3% | 0.0% | 0.0% | 3471 ms | 0.0381 τ | 3.17 |
| outage (SN64 down) | **SubnetMesh (검증 포함)** | 100.0% | 100.0% | 100.0% | 0.0% | 4301 ms | 0.1210 τ | 5.98 |
| outage (SN64 down) | Static best-quality | 88.3% | 88.3% | 0.0% | 0.0% | 2168 ms | 0.0410 τ | 3.40 |
| outage (SN64 down) | Single subnet SN64 | 0.0% | 0.0% | 0.0% | 0.0% | 160 ms | 0 τ | 0.00 |
| adversarial (SN4+SN64 오염) | **SubnetMesh (검증 포함)** | 100.0% | 100.0% | 99.2% | 0.0% | 4239 ms | 0.1090 τ | 6.98 |
| adversarial | SubnetMesh (라우팅만, 검증 off) | 100.0% | 0.0% | 0.0% | 50.0% | 1465 ms | 0.0237 τ | 2.50 |
| adversarial | Static best-quality | 91.7% | 0.0% | 0.0% | 24.2% | 2198 ms | 0.0415 τ | 3.42 |
| adversarial | Round-robin | 98.3% | 0.0% | 0.0% | 49.6% | 1856 ms | 0.0477 τ | 3.98 |
| adversarial | Single subnet SN64 | 95.0% | 0.0% | 0.0% | 98.8% | 1078 ms | 0.0237 τ | 1.00 |

- **적대적 시나리오**: 오염된 원 응답 60건 중 **100.0%(60/60)를 REPLACED로 탐지**, 정직한 원 응답에 대한 오탐 교체 **0.0%**. Static best-quality는 같은 조건에서 작업 성공률 0.0%·fabricated 채택 24.2%.
- **Outage**: SN64가 죽어도 폴백·서킷 브레이커로 완료율 100.0% (Static 88.3%, 단일 서브넷 0%).
- **Degraded**: 2.5~4× 지연 악화에서 성공률 100.0% vs Static 63.3%.
- **트레이드오프(정직하게)**: 검증은 병렬 추가 라운드 때문에 calm 지연 3969 ms vs 2200 ms, 비용 0.093 τ vs 0.042 τ로 약 1.8~2.2×다. 검증을 끄면 라우팅만으로 calm 1471 ms·0.024 τ지만, 적대적 시나리오에서 fabricated 채택이 50%로 뛴다 — 검증이 안전층이라는 것을 수치가 보여준다.

### 4.2 품질 게이트 (오프라인 실행 결과)

| 게이트 | 명령 | 결과 |
|---|---|---|
| 단위·통합 테스트 | `python3 -m pytest` | **108 passed** |
| 정적 타입 | `python3 -m mypy subnetmesh tests` | **0 errors** (25 files) |
| 린트 | `python3 -m ruff check .` | **All checks passed** |
| 릴리스 번들 | `python3 scripts/build_release.py` | `dist/` 생성 + 바이트컴파일 + 자산 크기/외부참조 검사 + manifest + 번들 스모크 **OK** |
| 시크릿·개인정보 스캔 | `python3 scripts/scan_secrets.py` | **0 findings** |
| 브라우저 E2E | `python3 scripts/e2e_playwright.py` | **9 steps PASS, console/page errors 0**, 스크린샷 7장 (`docs/screenshots/`, `docs/e2e-result.json`) |

`scripts/verify_all.sh`가 위 8단계를 한 번에 실행한다. Chromium 시스템 라이브러리가 별도 경로에 있는 호스트에서는 `PLAYWRIGHT_LD_LIBRARY_PATH=<chromium syslibs>`를 지정한다.

## 5. CLI·API 사용법

```bash
pip install -r requirements.txt          # fastapi·uvicorn·pydantic (+ dev: pytest, mypy, ruff, playwright)
python3 -m subnetmesh demo               # calm → adversarial → outage 데모
python3 -m subnetmesh run "SN1·SN4·SN64 추론 비용과 지연을 비교하고 추천해줘" --scenario adversarial --seed 1
python3 -m subnetmesh run "Explain fallback routing" --json > result.json
python3 -m subnetmesh run "..." --ledger ledger.jsonl   # 해시 체인 파일에 영속화
python3 -m subnetmesh ledger-verify ledger.jsonl        # 무결성 검증(변조 시 exit 1)
python3 -m subnetmesh bench --seeds 15                  # reports/bench.md·json 재생성
python3 -m subnetmesh serve --port 8000                 # 웹 콘솔 http://127.0.0.1:8000
```

| API | 설명 |
|---|---|
| `GET /api/health` · `GET /api/meta` | 상태·서브넷 카탈로그·시나리오·샘플 작업 |
| `GET /api/network` | 8개 서브넷 신뢰도, 브레이커 상태, 마이너 EWMA 통계 |
| `POST /api/run` | `{task, scenario, seed, quality, latency, cost, verify, max_attempts}` → 전체 실행 추적 |
| `GET /api/ledger?limit=100` · `POST /api/ledger/verify` | 레코드 목록·체인 검증 |
| `POST /api/reset` | 런타임 상태·ledger 초기화 |

## 6. 저장소 구조

```
bittensor-subnet-agent/
├── subnetmesh/
│   ├── models.py        # 데이터 모델(정책·시나리오·응답·검증 결과)
│   ├── catalog.py       # 8개 서브넷·24개 마이너 prior, 시나리오, 상수
│   ├── planner.py       # 작업 → capability 단계
│   ├── router.py        # 다중목표 점수·서킷 브레이커·trust 상태
│   ├── simulator.py     # 결정론적 SHA-256 시드 시뮬레이터
│   ├── adapters.py      # SubnetAdapter 프로토콜, SimulatedAdapter, LiveHttpAdapter(설정 게이트)
│   ├── verifier.py      # Jaccard 합의 클리크·quorum·outlier/dissent
│   ├── ledger.py        # 해시 체인 provenance ledger
│   ├── orchestrator.py  # plan→route→invoke→verify→ledger
│   ├── benchmark.py     # 5개 정책 × 4개 시나리오 벤치마크
│   ├── api.py           # FastAPI REST + 정적 콘솔
│   └── cli.py           # run/demo/serve/bench/ledger-verify
├── web/                 # index.html · styles.css · app.js (제로 빌드)
├── tests/               # 108개 테스트 (단위·통합·API·CLI·벤치·어댑터)
├── scripts/             # build_release.py · e2e_playwright.py · scan_secrets.py · verify_all.sh
├── docs/SUBMISSION.md   # HackQuest 제출용 영문 문서(트랙 매핑·데모 큐시트·체크리스트)
├── docs/screenshots/    # E2E 스크린샷 7장 · e2e-result.json
├── reports/             # bench.md · bench.json (실측)
├── dist/                # build_release.py 산출물 (gitignore 대상)
└── LICENSE (MIT)
```

## 7. 사전 프로젝트 공개 및 라이선스

- SubnetMesh는 해커톤 기간(2026-12)에 새 저장소로 작성됐다. 이전 해커톤 수상작 코드나 외부 프로젝트 코드를 포함하지 않는다. 같은 기간 탐색한 별도 도구(서브넷 메커니즘 감사 CLI `taoscope`)는 이 저장소와 무관하며 코드를 재사용하지 않았다.
- AI 도구: 구현·문서·테스트 작성에 AI 어시스턴트를 사용했다.
- 라이선스: MIT (`LICENSE`). 공개 저장소: <https://github.com/antjs2109-make/subnetmesh> (2026-12-28 공개). 데모 영상 녹화와 HackQuest 제출은 마감 2027-01-20 00:59 KST 전에 진행한다.

제출용 영문 문서는 [`docs/SUBMISSION.md`](docs/SUBMISSION.md), 상세 벤치마크 표는 [`reports/bench.md`](reports/bench.md)를 참고.
