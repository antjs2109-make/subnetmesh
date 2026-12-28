# SubnetMesh — HackQuest Submission Pack

**Hackathon:** 2026 Bittensor Global Hackathon (Federation × HackQuest)
**Track:** Track 3 — Build with Subnets
**Sub-tracks:** Multi-subnet products · Bittensor AI agents · Inference-powered apps
**Deadline (UTC+8):** **Jan 19, 2027, 11:59 PM → 2027-01-20 00:59 KST** (re-checked 2026-12-24; official dates extended from Jan 12 to Jan 19)
**Checkpoint #2 — Working Prototype:** Dec 13 16:00 – **Dec 25 15:59 UTC = 2026-12-26 00:59 KST** · **Awards announcement:** Jan 23 15:59 UTC = 2027-01-24 00:59 KST · **Participants:** 727+ (2026-12-24)
**Repository:** <https://github.com/antjs2109-make/subnetmesh> (public, MIT; this folder `work/bittensor-subnet-agent/` is the repository root)
**License:** MIT

---

## 1. Project Overview & Track Selection

**SubnetMesh** turns a natural-language task into a verified multi-subnet execution: a deterministic planner splits it into capability steps (`search → [score] → reason → verify → generate`), a dynamic router picks the best `(subnet, miner)` pair from **8 Bittensor subnets (24 modeled miners)** using quality, reliability, latency and cost, automatic fallback keeps execution alive when a subnet fails, and **cross-subnet verification** catches and replaces fabricated answers by requiring agreement between *distinct subnets*. Every routing decision and verification check is written to a **hash-chained provenance ledger**.

**One line:** Route AI agent work across 8 Bittensor subnets, verify every answer with independent subnets, and prove what happened in a tamper-evident ledger.

**Track selection rationale.** Track 3 rewards products where subnet commodities (inference, search, scoring, prediction) contribute meaningfully to core functionality and where multiple distinct subnets are integrated. SubnetMesh does not just call one subnet: each task step uses a different subnet's commodity, and every optional step uses a *different* subnet's commodity to independently cross-check the first. Track 3 requires no testnet NetUID, only an open-source repo, a working prototype, a demo video and a short pitch.

**Target user.** (1) AI-agent developers who want decentralized inference/search without a single-provider failure point; (2) teams that need verifiable outputs for procurement, research or risk briefs; (3) subnet owners who want distribution as routed, quality-monitored commodities.

---

## 2. The Problem

- Each Bittensor subnet is its own marketplace with its own quality, latency, cost and uptime. Wiring several of them into one product means manually picking routes, handling failures and trusting whichever subnet answered.
- A single compromised or broken miner/subnet silently poisons an agent's output. Centralized LLM routers (OpenRouter-style) only list model endpoints; they have no notion of **netuid-independent consensus** or **verifiable routing evidence**.
- Subnet diversity is the unique asset Bittensor offers here: two answers from two different subnets, produced by independently incentivized miners, can cross-check each other in a way a single provider's replicas cannot.

## 3. Solution

### 3.1 Pipeline

1. **Plan** — keyword cues (English + Korean) decide whether a `search` step and/or a `score` step is needed; every plan ends `reason → verify → generate`. Example: a research brief becomes 4 steps; a risk/forecast task becomes 5 steps (adding `score`).
2. **Describe commodities** — each subnet advertises capability priors for `search, reason, generate, verify, score` and its modeled miners expose reliability, latency multiplier, quality delta and cost multiplier.
3. **Route** — every candidate endpoint is scored:

   `score = w_q·(quality × trust) + w_r·reliability_ewma + w_l·(1 − latency_ema/1500ms) + w_c·(1 − cost/0.025τ)`

   Default weights: quality 0.50 · reliability 0.15 · latency 0.25 · cost 0.25 (exposed as sliders in the console and fields in the API).
4. **Fallback & circuit breaker** — a failed endpoint is skipped; after 2 consecutive failures a subnet's breaker opens for 3 routing calls and then allows one half-open probe from its most reliable remaining miner. A subnet that fails inside a step is not retried with another of its miners in that same step, so traffic moves to a different subnet.
5. **Cross-subnet verification** — after the primary answer, the router selects up to 2 additional subnets with capability quality ≥ 0.65 (distinct netuids, one voter per netuid) and compares claim sets with Jaccard similarity (threshold 0.40).
   - Maximal-clique consensus over sources; cliques are taken on *direct* pairwise agreement, not transitive chains.
   - `ACCEPTED` — primary is in the majority clique, or is directly compatible with it.
   - `REPLACED` — an independent clique outvotes primary; the highest-quality consensus member is adopted and the primary subnet is flagged as an outlier (trust ×0.35).
   - `INCONCLUSIVE` — no majority; up to 2 tie-breaker subnets (quality ≥ 0.50) are queried one at a time until a majority forms; otherwise the primary answer is returned with low confidence (0.30).
   - `UNVERIFIED` — no verifier answered, or verification disabled.
   - Dissent with similarity < 0.20 to the adopted answer is treated as fabricated (trust ×0.50); larger disagreement is logged as noise without penalty.
   - **Dynamic trust**: outliers ×0.35, fabricated dissent ×0.50, consensus participation +0.02–0.03; trust ≤ 0.25 → **quarantine** (excluded from routing).
6. **Provenance ledger** — each step appends one record: policy weights, top candidate scores, all attempts, verifier calls, verification checks, adopted output, and `prev_hash`. `verify()` detects payload edits, `prev_hash` relinking, reordering and deletion.

### 3.2 Subnet integrations (8 distinct subnets → +10 bonus tier)

| NetUID | Name | Public role used | Share of core value |
|---|---|---|---|
| 64 | Chutes | Serverless inference | Primary fast/cheap `reason` & `generate` workhorse |
| 53 | engy | Verified frontier inference | High-quality `reason`/`generate` alternative and top verifier |
| 4 | Targon | Compute marketplace / inference | Highest `reason` prior; quality-first policy target |
| 1 | Text Prompting | Prompt generation & reasoning | Best `generate` prior; long-form answer composer |
| 22 | Desearch | Decentralized search | Best `search` prior; evidence gathering and search verification |
| 13 | Data Universe | Web/social data collection | Cheap, fast `search` alternative for cost-focused policies |
| 18 | Zeus | Forecasting & prediction | `score`/forecast step and calibrated verification |
| 44 | Score | Scoring & calibrated verification | Primary `verify` step and high-stakes `score` step |

Each integration is functional and exercised on every task: a typical run uses **5.6–7.0 distinct subnets** (measured mean per task), and the 8-subnet catalog is covered across tasks/policies. The capability matrix, per-step candidate tables and ledger records make every subnet's contribution inspectable. Multiple miners per subnet are used for endpoint-level fallback and EWMA reliability learning.

### 3.3 Why Bittensor (Suitability)

- The product's core safety property — **netuid-independent quorum** — only exists because Bittensor has many independently incentivized subnets/miners producing the same kinds of commodities. The verifier treats netuid as the voting unit, so one subnet's miners cannot outvote honest subnets by registering more hotkeys.
- Routing rewards subnet operators through actual usage: a subnet that returns verifiable, high-quality, fast answers earns more routed calls (and its miners earn more requests), while outliers lose trust and are quarantined. The router's trust/quality state is exactly the competitive signal Bittensor's incentive mechanism produces.
- The provenance ledger's hash-chain is designed to be anchored on-chain (roadmap: periodic Merkle root commitment on Bittensor), making routing/verification history publicly auditable without trusting our server.

### 3.4 Architecture

```
web console (vanilla HTML/CSS/JS, zero build)
     │  REST
FastAPI (subnetmesh/api.py) ── CLI (subnetmesh/cli.py)
     │
Orchestrator ── Planner ── Router (score, circuit breaker, trust)
     │                         │
     │                    SubnetAdapter protocol
     │                    ├─ SimulatedAdapter (deterministic, offline)
     │                    └─ LiveHttpAdapter (JSON contract, disabled by default)
     ├─ Verifier (Jaccard maximal-clique quorum, tie-break escalation, outlier/dissent)
     └─ ProvenanceLedger (SHA-256 hash chain, JSONL persistence, verify())
```

**Repository map**

```
subnetmesh/    models, catalog, planner, router, simulator, adapters, verifier,
               ledger, orchestrator, benchmark, api, cli
web/           index.html, styles.css, app.js
tests/         108 tests (pytest)
scripts/       build_release.py, e2e_playwright.py, scan_secrets.py, verify_all.sh
docs/          SUBMISSION.md, screenshots/, e2e-result.json
reports/       bench.md, bench.json
```

### 3.5 Simulated vs. real — disclosure

This prototype is **100% offline and deterministic**. It makes no Bittensor RPC calls, uses no wallet/TAO and requires no API key.

- **Modeled:** subnet capability priors, latency, cost and per-miner reliability/quality profiles are pattern-modeled from public subnet directory descriptions (Dec 2026), not measured from live metagraphs. Claim contents are synthetic deterministic tokens used to exercise routing and consensus.
- **Real, running code:** planner, router scoring, circuit breaker, EWMA reliability, trust/quarantine, verifier consensus logic, ledger hashing/verification, REST API, CLI, web console, benchmark harness, live-adapter boundary.
- **Live path:** `LiveHttpAdapter` implements the generic JSON contract `POST {base_url}/invoke` → `{claims, text, cost_tao, quality}` with timeout/error mapping, and is covered by tests using an injected transport. It raises `LiveAdapterDisabled` unless explicitly enabled with a `base_url`; no credentials are needed to run or verify the repository.

---

## 4. Evaluation (measured, reproducible)

Command: `python3 -m subnetmesh bench --seeds 15` → 15 seeds × 4 tasks = **60 independent runs per scenario/policy**, fresh runtime per run, identical simulator/seed/scenario across policies. Success = all steps completed, mean claim F1 ≥ 0.75, and zero adopted fabricated claims. All latency/cost values are simulated relative units.

| Scenario | Policy | Completion | Task success | Verified steps | Fabricated adoption | Latency mean / p95 | Cost τ | Distinct subnets |
|---|---|---|---|---|---|---|---|---|
| calm | **SubnetMesh (verify on)** | 100.0% | 100.0% | 100.0% | 0.0% | 3969 / 4498 ms | 0.0933 | 5.57 |
| calm | SubnetMesh routing only (verify off) | 100.0% | 100.0% | 0.0% | 0.0% | 1471 / 1704 ms | 0.0240 | 2.58 |
| calm | Static best-quality | 95.0% | 95.0% | 0.0% | 0.0% | 2200 / 2642 ms | 0.0420 | 3.47 |
| degraded | **SubnetMesh (verify on)** | 100.0% | 100.0% | 98.8% | 0.0% | 7292 / 8924 ms | 0.0954 | 5.87 |
| degraded | Static best-quality | 63.3% | 63.3% | 0.0% | 0.0% | 3471 / 5337 ms | 0.0381 | 3.17 |
| outage (SN64 down) | **SubnetMesh (verify on)** | 100.0% | 100.0% | 100.0% | 0.0% | 4301 / 4881 ms | 0.1210 | 5.98 |
| outage (SN64 down) | Static best-quality | 88.3% | 88.3% | 0.0% | 0.0% | 2168 / 2611 ms | 0.0410 | 3.40 |
| outage (SN64 down) | Single subnet SN64 | 0.0% | 0.0% | 0.0% | 0.0% | 160 / 160 ms | 0.0000 | 0.00 |
| adversarial (SN4+SN64 poisoned) | **SubnetMesh (verify on)** | 100.0% | 100.0% | 99.2% | 0.0% | 4239 / 4738 ms | 0.1090 | 6.98 |
| adversarial | SubnetMesh routing only (verify off) | 100.0% | 0.0% | 0.0% | 50.0% | 1465 / 1729 ms | 0.0237 | 2.50 |
| adversarial | Static best-quality | 91.7% | 0.0% | 0.0% | 24.2% | 2198 / 2592 ms | 0.0415 | 3.42 |
| adversarial | Round-robin | 98.3% | 0.0% | 0.0% | 49.6% | 1856 / 2036 ms | 0.0477 | 3.98 |
| adversarial | Single subnet SN64 | 95.0% | 0.0% | 0.0% | 98.8% | 1078 / 1172 ms | 0.0237 | 1.00 |

**Headline results**

- **Fault detection:** 60/60 poisoned-primary steps (100.0%) were caught and replaced (`REPLACED`); fabricated-claim adoption **0.0%**; false replacement of honest primaries **0.0%**.
- **Outage resilience:** 100.0% completion with SN64 down vs 88.3% static best-quality, 0% single-subnet and 0% capability-blind round-robin.
- **Degraded latency:** 100.0% task success vs 63.3% static best-quality under 2.5–4× slowdown on SN22/SN64/SN4.
- **Case study (adversarial, seed 1):** `s2-reason` primary SN64 returned fabricated claims → outvoted by SN53 + SN1 consensus → adopted SN53, SN64 flagged outlier (trust 1.00→0.35); `s4-generate` SN53 verified with SN1; SN4 dissent flagged (trust 1.00→0.50). Full trace in `reports/bench.md`.
- **Honest trade-off:** verification adds one parallel verification round: calm latency 3969 ms vs 2200 ms and cost 0.093 τ vs 0.042 τ. Turning verification off gives 1471 ms / 0.024 τ, but fabricated adoption jumps to 50% in the adversarial scenario — verification is the safety layer, not overhead to hide.

**Other verification gates (offline):** `pytest` 108 passed · `mypy subnetmesh tests` 0 errors (25 files) · `ruff check .` all passed · release bundle build OK · secret/PII scan 0 findings · Playwright E2E 9 steps PASS with 0 console/page errors and 7 screenshots.

**Known limitations:** all subnet behavior is simulated; client-side console state is in-memory per server process; the live adapter contract is a generic skeleton that each subnet deployment must map to its real API; claim-level agreement uses token-set Jaccard on synthetic claims rather than semantic equivalence of free text.

---

## 5. Judging Criteria Mapping (Track 3)

| Criterion (weight) | How SubnetMesh addresses it |
|---|---|
| Product relevance & utility (20%) | Ships an end-user console + REST API + CLI that turns a task into a verified multi-subnet run, with routing rationale and audit trail. Immediate value for agent builders who need reliable decentralized inference/search and evidence of how an answer was produced. |
| Effective use of Bittensor subnets (20%) | 8 distinct subnets integrated with capability-specific roles (+10 bonus tier for 5+). Every step uses the subnet's actual commodity (search → SN22/SN13, reasoning → SN64/SN53/SN4/SN1, scoring → SN44/SN18, verification → SN44/SN53/…) and checks it with a different subnet. Mean 5.57–6.98 distinct subnets per task. |
| Creativity & innovation (15%) | Netuid-diversity quorum that a compromised subnet cannot outvote with its own miners; maximal-clique consensus with tie-break escalation; fabrication-vs-noise dissent classification; trust/quarantine learning from verification outcomes; hash-chained provenance ledger tying route → attempts → verification → answer. |
| Technical execution & reliability (15%) | 108 tests, mypy/ruff clean, deterministic simulator with reproducible seeds, circuit breaker + fallback, API + CLI + web console verified by real-browser Playwright E2E, release bundle build, secret scan. Benchmarks show 100% detection, 0% false replacement and 100% completion under outage. |
| Product design & UX (10%) | Dark mission-control console: one-click sample tasks, scenario picker, policy sliders, step pipeline with verdict badges, primary vs adopted answers, similarity bars per verifier, candidate score table, ledger tab with one-click chain verification, network tab with trust/breaker/miner stats. Fully responsive; zero external assets. |
| Competitive advantage (10%) | Centralized routers cannot offer netuid-independent consensus or verifiable routing evidence. Compared with naive multi-subnet scripts, SubnetMesh keeps 100% task success in adversarial simulation vs 0% for best-quality/round-robin/single-subnet baselines, and 100% completion in outage vs 88.3%/0%. |
| Growth & commercialization potential (10%) | Router-as-a-service API, compliance-style verified-run reports, subnet placement/analytics for operators, enterprise SLA console. Roadmap: wire live adapters (SN22, SN64, SN53, SN44, SN18), replace modeled priors with metagraph-derived miner metrics + live latency observations, anchor ledger roots on Bittensor, add budgeted/quorum policy presets. |

---

## 6. Demo Video Cue Sheet (~2:30)

| Time | Shot | What to show / say |
|---|---|---|
| 0:00–0:15 | Landing console (`01-landing.png`) | "One task, eight Bittensor subnets, every answer cross-checked." Point at simulator badge and ledger pill. |
| 0:15–0:30 | Network tab (`02-network-initial.png`) | 8 subnets / 24 miners, capability matrix (search → SN22/SN13, reason → SN64/SN53/SN4, verify/score → SN44/SN18). |
| 0:30–0:55 | Calm run, sample "Research brief" (`03-calm-run.png`) | Click Run. Walk the pipeline SEARCH → REASON → VERIFY → GENERATE, all ACCEPTED, support 2–3/3, candidate score table, ledger head. |
| 0:55–1:30 | Adversarial scenario, same task (`04-adversarial-run.png`) | Show s2-reason: primary SN64 claims marked FAB, verification checks similarity bars (0.0x), verdict **REPLACED**, adopted SN53 consensus, outlier SN64 → trust 1.00→0.35. Explain netuid-diversity quorum. |
| 1:30–1:50 | Provenance ledger (`05-provenance-ledger.png`) | Expand a record, click **Verify chain** → green "Chain valid · 8 records". Mention payload edit breaks the hash. |
| 1:50–2:10 | Network tab after runs (`06-network-after.png`) | SN64 trust 0.35, outlier count 1, breaker state; run once more → SN64 quarantined and traffic avoids it. |
| 2:10–2:25 | Terminal | `python3 -m subnetmesh bench --seeds 15` / open `reports/bench.md`: 100% fault detection, 0% fabricated adoption, 100% completion outage; `pytest` 108 passed. |
| 2:25–2:30 | Closing | Track 3, 8 subnets, repo + MIT license; roadmap: live adapters, metagraph-calibrated priors, on-chain ledger anchor. |

**Recording notes:** start server with `python3 -m subnetmesh serve --port 8000`; all steps are offline and reproducible; record at 1440×1000 or 1920×1080; no credentials or personal data are visible.

---

## 7. Short Pitch (written summary)

**Problem.** Multi-subnet AI agents are only as trustworthy as the worst subnet they call. Today there is no easy way to route across heterogeneous Bittensor commodities, survive a subnet failure, or prove that an answer was independently verified.

**Product.** SubnetMesh is the routing + verification layer for Bittensor AI agents. It plans a task into capability steps, routes each step across 8 subnets using quality/reliability/latency/cost scoring with dynamic trust and circuit breakers, cross-checks answers with independent subnets (netuid-diverse quorum, tie-break escalation, outlier quarantine) and writes a tamper-evident provenance ledger.

**Why now / why Bittensor.** Bittensor's many specialized subnets produce overlapping commodities with independent incentives — the only setup where cross-subnet verification gives a trust guarantee that a centralized router cannot. Our simulation shows 100% poisoned-primary detection with 0% false replacements and 100% completion when the primary subnet is down.

**Go-to-market.** (1) Developer API/self-hosted console for agent teams — usage-based routing fee per verified call; (2) verified-run reports for research/procurement teams (audit-grade provenance); (3) subnet operator analytics/placement to win routed volume. First customers: open-source agent frameworks and subnet teams wanting real distribution. Roadmap: live adapters → metagraph-calibrated miner metrics → on-chain ledger anchoring → SLAs for enterprises.

---

## 8. Submission Checklist

- [x] Project overview & track selection (this document, §1)
- [x] Open-source repository with setup instructions — README top-3 commands + §5 (public: https://github.com/antjs2109-make/subnetmesh, pushed 2026-12-28)
- [x] Functional prototype / PoC — CLI, REST API, web console, 108 tests, E2E PASS
- [x] Technical documentation — README.md, this file, reports/bench.md, docs/e2e-result.json
- [x] Testnet deployment — **not required for Track 3** (Track 1 only)
- [ ] Demo video / live walkthrough — cue sheet in §6 (to record; ~2:30)
- [x] Short pitch — §7
- [x] Pre-existing project disclosure — new repository built during the hackathon window; no previously awarded project code; unrelated earlier exploration (`taoscope`) not included
- [ ] HackQuest account / team registration & final submission form — owner action (account, GitHub link, video link)
- [x] No secrets, credentials, wallets or personal data in the repository (scan: 0 findings)

**Owner-side remaining actions:** (1) ~~create public GitHub repo and push this folder~~ done 2026-12-28 — https://github.com/antjs2109-make/subnetmesh; (2) record the demo video per §6; (3) paste §1/§7 summary and links into the HackQuest submission form before **2027-01-20 00:59 KST** (internal target 2027-01-18). Track 3 judging includes a bonus of up to +10 for meaningful integration of 5+ distinct subnets (SubnetMesh integrates 8).

---

## 9. Appendix — Commands & Evidence

```bash
# 1) Tests / types / lint
python3 -m pytest                                   # 108 passed
python3 -m mypy subnetmesh tests                    # 0 errors (25 files)
python3 -m ruff check .                             # all checks passed

# 2) Release bundle + secret scan + browser E2E
python3 scripts/build_release.py                    # dist/ + MANIFEST.sha256 + smoke
python3 scripts/scan_secrets.py                     # 0 findings
python3 scripts/e2e_playwright.py                   # 9 steps PASS, 7 screenshots

# 3) Reproduce benchmark numbers
python3 -m subnetmesh bench --seeds 15              # reports/bench.json + bench.md

# 4) Full pipeline
bash scripts/verify_all.sh
```

Evidence files: `reports/bench.md`, `reports/bench.json`, `docs/e2e-result.json`, `docs/screenshots/01-landing.png` … `07-mobile.png`.
