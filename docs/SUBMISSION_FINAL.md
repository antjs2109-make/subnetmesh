# 2026 Bittensor Global Hackathon — 최종 제출팩 (SUBMISSION_FINAL)

> **대회:** 2026 Bittensor Global Hackathon (Federation × HackQuest · Bitstarter) · **Track 3 — Build with Subnets**
> **공식 페이지:** <https://www.hackquest.io/hackathons/2026-Bittensor-Global-Hackathon> · <https://federation.opentensor.ai/>
> **신청 방법:** HackQuest 계정 → 대회 페이지 Register(팀) · 제출 창(2026-11-26 11:00 ~ 2027-01-19 10:59 EST)에 프로젝트 제출
> **원장 ID:** `gl-bittensor-global-2027` · **참가비:** 없음 · **1~5인 팀** · 18+ · 전 세계
> **마감:** **2027-01-20(수) 00:59 KST** — Jan 19, 2027 11:59 PM UTC+8 (당초 Jan 12에서 **연장**) · 로스터 확정도 이 마감
> **상금 풀:** **$17,000** — Build a Subnet $11,000 · Developer Tools & Infrastructure $3,000 · **Build with Subnets $3,000 (1위 $1,500 · 2위 $1,000 · 커뮤니티상 5×$100)**
> **공식 재확인:** 2026-12-25 06:10 KST (로그아웃 열람) — 일정 **27 Nov – 19 Jan 2027 (UTC+8)** · 참가 **800+** · 등록 마감 카운트다운 25일 · 상금·트랙·심사·자격 변동 없음 · "Registration 25 days left"
> **로컬 정본:** `work/bittensor-subnet-agent/` — **SubnetMesh v1.0.0** (MIT · 오프라인 · FastAPI + CLI + 웹 콘솔)
> **이 문서의 상태:** 제출 직전 복붙용 최종본 (2026-12-25 06:2x KST) · **2026-12-28 공개 GitHub 저장소 push 완료: <https://github.com/antjs2109-make/subnetmesh>** · HackQuest 로그인·등록·제출·X 게시 0건

---

## 0. 30초 요약 — 지금 남은 것

| # | 할 일 | 누가 | 걸리는 시간 |
|---|---|---|---|
| 1 | ~~공개 GitHub 저장소로 push → URL 확보~~ ✅ **완료 (2026-12-28)** — <https://github.com/antjs2109-make/subnetmesh> (public · MIT) | 문규님 계정으로 push 완료 | — |
| 2 | **데모 영상 ~2:30 녹화** — `docs/SUBMISSION.md` §6 큐시트 · `python3 -m subnetmesh serve --port 8000` · 스크린샷 7장 사용 | 문규님 | 20분 |
| 3 | HackQuest 가입/로그인 → 대회 Register(팀 이름·팀원 1~5) | 문규님 | 10분 |
| 4 | 제출 폼에 §2 복붙 블록 입력 — 개요·트랙 3·repo·영상·짧은 피치·pre-existing 공개 | 문규님 | 10분 |
| 5 | 제출 완료 확인 (마감 `2027-01-20 00:59 KST`) · 수상 시 KYC + USDC 지갑 주소 | 문규님 | — |

**남은 토큰 (미채워진 상태로 제출 금지):** `⟨HACKQUEST_ACCOUNT⟩` · `⟨DEMO_VIDEO_URL⟩` · `⟨TEAM_MEMBERS⟩` · `⟨WALLET_ADDRESS⟩`(수상 시) · ~~`⟨GITHUB_REPO_URL⟩`~~ → `https://github.com/antjs2109-make/subnetmesh` (2026-12-28 치환 완료)

---

## 1. 공식 요강 (2026-12-25 재확인)

| 항목 | 확인값 |
|---|---|
| 일정 (UTC+8) | 대회 2026-11-27 ~ 2027-01-19 · **제출 마감 Jan 19 2027 11:59 PM UTC+8 = 2027-01-20 00:59 KST** · 수상 발표 Jan 23 2027 10:59 EST = **2027-01-24 00:59 KST** |
| 단계 | Checkpoint #1 Project Proposal (11/30–12/9) · **Checkpoint #2 Working Prototype (12/13–12/25 10:59 EST = 12/26 00:59 KST)** · Holiday Break (12/22–1/3) · Phase 4 Testing & Finalization (1/3–1/18) |
| 참가 규모 | **800+** (12-24 727+ → 12-25 800+) |
| 자격 | 전 세계 18+ · 팀 1~5인 · 1인 1팀 1프로젝트 · 로스터는 제출 마감에 잠김 |
| 상금 | $17,000 — Track 1 Build a Subnet $11,000 (1위 $7,000 + Bitstarter 인큐베이션 패스트트랙 · 2위 $2,000 · 3위 $1,000 · 커뮤니티 10×$100) / Track 2 Developer Tools & Infrastructure $3,000 (1위 $1,500 · 2위 $1,000 · 커뮤니티 5×$100) / **Track 3 Build with Subnets $3,000** (1위 $1,500 · 2위 $1,000 · 커뮤니티 5×$100) |
| 지급 | 수상 발표 후 30일 내 **온체인 USDC** · 표준 KYC/제재 검증 · 수령자가 지갑 주소 제출 |
| Track 3 제출물 | ① Project Overview & Track Selection ② **GitHub Repository & Working Prototype** (오픈소스·설치 안내·기술 문서) ③ **Demo Video** 또는 라이브 워크스루 ④ Short Pitch (덱 또는 문서) · **테스트넷 NetUID 불필요 (Track 1 전용)** |
| Track 3 심사 | Product relevance & utility **20%** · Effective use of Bittensor subnets **20%** · Creativity & innovation **15%** · Technical execution & reliability **15%** · Product design & UX **10%** · Competitive advantage **10%** · Growth & commercialization **10%** |
| **다중 서브넷 보너스** | 2개 +3 · 3개 +6 · 4개 +8 · **5개 이상 +10** (기능·실증·핵심 기여 필수; 같은 서브넷의 여러 모델은 1개로 계산) · 최고 110점 |
| Pre-existing 프로젝트 | **허용, 단 README·제출 폼에 명확히 공개** 필수. 심사는 해커톤 기간에 새로 만든 코드·기능만 평가. 이전 수상작은 실질 신규 개발 없이는 불가 |
| AI 규정 | 별도 AI 사용 금지 조항 없음 — AI 어시스턴트 사용을 README에 명시(SubnetMesh는 명시함) |

---

## 2. HackQuest 제출 필드별 복붙 블록

### Project name

```
SubnetMesh
```

### Track selection

```
Track 3 — Build with Subnets
```

### Project overview / description

```
SubnetMesh turns a natural-language task into a verified multi-subnet execution: a deterministic planner splits it into capability steps (search → [score] → reason → verify → generate), a dynamic router picks the best (subnet, miner) pair from 8 Bittensor subnets (24 modeled miners) using quality, reliability, latency and cost, automatic fallback and circuit breakers keep execution alive when a subnet fails, and cross-subnet verification catches and replaces fabricated answers by requiring agreement between distinct subnets. Every routing decision and verification check is written to a hash-chained provenance ledger.

One line: Route AI agent work across 8 Bittensor subnets, verify every answer with independent subnets, and prove what happened in a tamper-evident ledger.

Why Bittensor: the core safety property — netuid-independent quorum — only exists because Bittensor has many independently incentivized subnets producing overlapping commodities. The verifier treats netuid as the voting unit, so one subnet's miners cannot outvote honest subnets by registering more hotkeys. Routing rewards subnet operators through actual usage: a subnet that returns verifiable, high-quality, fast answers earns more routed calls, while outliers lose trust and are quarantined.

Integrations (8 distinct subnets → +10 bonus tier): SN64 Chutes (serverless inference) · SN53 engy (verified frontier inference) · SN4 Targon (compute marketplace) · SN1 Text Prompting (prompt generation & reasoning) · SN22 Desearch (decentralized search) · SN13 Data Universe (web/social data) · SN18 Zeus (forecasting) · SN44 Score (scoring & calibrated verification). A typical run uses 5.6–7.0 distinct subnets.

Measured (offline deterministic simulator, 15 seeds × 4 tasks = 60 runs per policy): 100% of 60 poisoned-primary steps caught and REPLACED, 0% fabricated-claim adoption, 0% false replacement of honest primaries; 100% completion with SN64 down (static best-quality 88.3%, single subnet 0%); 108 tests, mypy 0/25, ruff clean, Playwright E2E 9 steps PASS.

Disclosure: this prototype is 100% offline — subnet capability priors, latency, cost and miner reliability are pattern-modeled from public subnet directory descriptions (Dec 2026), not measured from live metagraphs. LiveHttpAdapter implements a generic POST {base_url}/invoke JSON contract and is disabled unless explicitly enabled.

Repository: https://github.com/antjs2109-make/subnetmesh  ·  License: MIT
```

### GitHub Repository

```
https://github.com/antjs2109-make/subnetmesh
```

### Demo Video / live walkthrough

```
⟨DEMO_VIDEO_URL⟩   ← ~2:30, docs/SUBMISSION.md §6 큐시트 · 스크린샷 7장 (docs/screenshots/)
```

### Short pitch (written summary)

```
Problem. Multi-subnet AI agents are only as trustworthy as the worst subnet they call. Today there is no easy way to route across heterogeneous Bittensor commodities, survive a subnet failure, or prove that an answer was independently verified.

Product. SubnetMesh is the routing + verification layer for Bittensor AI agents. It plans a task into capability steps, routes each step across 8 subnets using quality/reliability/latency/cost scoring with dynamic trust and circuit breakers, cross-checks answers with independent subnets (netuid-diverse quorum, tie-break escalation, outlier quarantine) and writes a tamper-evident provenance ledger.

Why now / why Bittensor. Bittensor's many specialized subnets produce overlapping commodities with independent incentives — the only setup where cross-subnet verification gives a trust guarantee that a centralized router cannot. Our simulation shows 100% poisoned-primary detection with 0% false replacements and 100% completion when the primary subnet is down.

Go-to-market. (1) Developer API/self-hosted console for agent teams — usage-based routing fee per verified call; (2) verified-run reports for research/procurement teams (audit-grade provenance); (3) subnet operator analytics/placement to win routed volume. First customers: open-source agent frameworks and subnet teams wanting real distribution. Roadmap: live adapters → metagraph-calibrated miner metrics → on-chain ledger anchoring → SLAs for enterprises.
```

### Team members

```
⟨TEAM_MEMBERS⟩   ← 1인(솔로)이면 본인만 · 최대 5인 · 제출 마감에 로스터 잠김
```

### Pre-existing project disclosure

```
Built during the hackathon window (December 2026) as a new repository. No previously awarded hackathon project code is included. An unrelated earlier exploration (the subnet mechanism audit CLI taoscope, documents/bittensor-global-2027) is not part of this repository and its code is not reused. AI assistants were used for implementation, documentation and tests (disclosed in README).
```

### Testnet NetUID (Track 1 only)

```
N/A — Track 3 submission (no testnet deployment required)
```

### Prize payout details (수상 시에만)

```
KYC: ⟨LEGAL_NAME⟩   ·   USDC wallet address: ⟨WALLET_ADDRESS⟩   ← 수상 통지 후 30일 내 제출
```

---

## 3. 제출 직전 체크리스트

- [x] `⟨GITHUB_REPO_URL⟩` → `https://github.com/antjs2109-make/subnetmesh` 치환 완료 (2026-12-28) · 남은 토큰: `⟨HACKQUEST_ACCOUNT⟩`·`⟨DEMO_VIDEO_URL⟩`·`⟨TEAM_MEMBERS⟩`
- [ ] 공개 저장소에 **시크릿·지갑·개인정보 0건** (`python3 scripts/scan_secrets.py` → 0 findings; `.env.example`만 있고 `.env` 없음)
- [ ] 공개 저장소에 `README.md` · `LICENSE`(MIT) · `docs/` · `reports/bench.md` · `docs/screenshots/`(7장) · `tests/` · `pyproject.toml` 포함
- [ ] `docs/SUBMISSION_FINAL.md` · `docs/VERIFY-20261225.txt`는 제출용 내부 메모 — 공개해도 무방하나 원치 않으면 push 전에 제외
- [ ] `README.md` 3줄 실행 가이드(`python3 -m subnetmesh demo` · `serve` · `pytest -q`)가 새 클론에서 실제로 도는가
- [ ] 데모 영상 2:30 — 랜딩 → Network → Calm run → **Adversarial(REPLACED)** → Ledger chain valid → Network trust 0.35 → bench
- [ ] Track 3 선택 · 팀 1~5인 · 18+ 확인
- [ ] 제출 마감 **2027-01-20 00:59 KST** 전 제출 · 제출 완료 화면 캡처
- [ ] 수상 시 KYC + USDC 지갑 주소 준비

### 공개 저장소 (실행 완료 2026-12-28)

```bash
cd work/bittensor-subnet-agent
git remote add origin https://github.com/antjs2109-make/subnetmesh.git
git push -u origin main
```

> 공개 저장소: <https://github.com/antjs2109-make/subnetmesh> (public · owner `antjs2109-make`) · 로컬 git 이력 `46c575f` + docs 커밋 `0e8b1f9` + 이 문서 갱신 커밋.

---

## 4. 게이트 재실행 결과 (2026-12-25 KST)

| 게이트 | 명령 | 결과 |
|---|---|---|
| 테스트 | `python3 -m pytest` | **108 passed**, 1 warning (0.84 s) |
| 타입 | `python3 -m mypy subnetmesh tests` | **Success: no issues found in 25 source files** |
| 린트 | `python3 -m ruff check .` | **All checks passed!** |
| 릴리스 번들 | `python3 scripts/build_release.py` | `dist/` + MANIFEST + 번들 스모크 OK (`steps=3 verified=3`) |
| 벤치마크 | `python3 -m subnetmesh bench --seeds 15` | poisoned-primary 검출 **100.0% (60/60)** · fabricated 채택 **0.0%** · false replacement 0.0% · outage 완료율 100.0% |
| 데모 CLI | `python3 -m subnetmesh demo` | calm → adversarial(REPLACED, SN64 trust 1.00→0.35) → outage · Provenance ledger **12 records, valid=True** |
| 시크릿 스캔 | `python3 scripts/scan_secrets.py` | scanned 44 files, 15 patterns — **findings: 0** |
| 브라우저 E2E | `PLAYWRIGHT_LD_LIBRARY_PATH=… python3 scripts/e2e_playwright.py` | **status PASS · 9 steps** · console/page errors 0 · 스크린샷 7장 |
| 전체 | `bash scripts/verify_all.sh` | **ALL VERIFICATION STEPS PASSED** |

> **환경 메모:** 이 호스트의 Chromium은 `PLAYWRIGHT_LD_LIBRARY_PATH=<chromium system libs 경로>`가 필요합니다(README에 기재된 변수). E2E 재실행 부산물(`reports/bench.*` 타임스탬프 · `docs/e2e-result.json` base_url 포트 · 스크린샷 재캡처)은 git checkout으로 원복했습니다.
> **이번 게이트 재실행에서 고친 것:** 없음(게이트 전부 통과 상태).

---

## 5. 정직한 한계

- **모든 서브넷 동작은 시뮬레이션**입니다 — capability prior·지연·비용·마이너 신뢰도는 2026-12 공개 서브넷 디렉터리 설명 기반 패턴 모델링 값이며 실제 메타그래프 측정치가 아닙니다. 라이브 RPC·지갑·TAO 호출 없음.
- `LiveHttpAdapter`는 제네릭 JSON 계약(`POST {base_url}/invoke`) 스켈레톤이며 각 서브넷 실 API 매핑은 배포 시 설정·구현이 필요합니다(기본 비활성).
- 검증은 병렬 추가 라운드 때문에 calm 지연 3969ms / 0.093τ vs 2200ms / 0.042τ (약 1.8~2.2×) — 검증을 끄면 적대적 시나리오에서 fabricated 채택이 50%로 상승.
- claim 동의는 합성 claim 토큰 집합의 Jaccard 유사도이며 자유 서술 문장의 의미 동등성 판정이 아닙니다.
- 콘솔 상태는 서버 프로세스 내 메모리 · ledger 파일 영속화는 CLI `--ledger` 옵션.
- 제출 폼의 정확한 필드명·배점 UI는 로그인 전에는 확인 불가 — 위 §2는 HackQuest 페이지에 공개된 제출 요구사항 기준 매핑.

---

## 6. 참고 파일

| 파일 | 역할 |
|---|---|
| `docs/SUBMISSION.md` | 영문 HackQuest 제출 문서 (트랙 매핑 · 데모 큐시트 · 체크리스트) |
| `reports/bench.md` · `reports/bench.json` | 벤치마크 상세 표 (15 seeds) |
| `docs/e2e-result.json` · `docs/screenshots/` | Playwright E2E 결과 · 스크린샷 7장 |
| `docs/architecture.svg` / `.png` | SubnetMesh 아키텍처 도식 (1600×900 논리 / 3200×1800) |
| `docs/VERIFY-20261225.txt` | 게이트 스냅샷 |
| `README.md` | 공개 저장소용 문서 (상단에 이 팩 링크) |
