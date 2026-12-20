# SubnetMesh benchmark (deterministic simulator)

- Generated: 2026-12-20T16:57:53.524916+00:00  ·  seeds: **15**  ·  tasks per seed: **4**  ·  success threshold: mean F1 ≥ 0.75
- Each run is independent (fresh runtime state) and uses the same deterministic simulator, seed and scenario across policies. All latency/cost figures are **simulated relative units** (ms / TAO-estimate), not live subnet measurements.

## Scenario: `calm`

| Policy | Completion | Task success | Mean F1 | Verified steps | Poisoned adoption | Outlier flag rate | Latency mean / p95 (ms) | Cost mean (τ) | Distinct subnets |
|---|---|---|---|---|---|---|---|---|---|
| SubnetMesh (adaptive + verification) | 100.0% | 100.0% | 0.928 | 100.0% | 0.0% | 0.0% | 3969 / 4498 | 0.0933 | 5.57 |
| SubnetMesh routing only (verify off) | 100.0% | 100.0% | 0.928 | 0.0% | 0.0% | 0.0% | 1471 / 1704 | 0.0240 | 2.58 |
| Static best-quality (no verify) | 95.0% | 95.0% | 0.934 | 0.0% | 0.0% | 0.0% | 2200 / 2642 | 0.0420 | 3.47 |
| Round-robin (no verify) | 96.7% | 96.7% | 0.848 | 0.0% | 0.0% | 0.0% | 1831 / 2015 | 0.0478 | 3.97 |
| Single subnet SN64 (no verify) | 85.0% | 83.3% | 0.806 | 0.0% | 0.0% | 0.0% | 1045 / 1174 | 0.0231 | 1.00 |

- False replacement on honest primaries: **0.0%** of steps.

## Scenario: `degraded`

| Policy | Completion | Task success | Mean F1 | Verified steps | Poisoned adoption | Outlier flag rate | Latency mean / p95 (ms) | Cost mean (τ) | Distinct subnets |
|---|---|---|---|---|---|---|---|---|---|
| SubnetMesh (adaptive + verification) | 100.0% | 100.0% | 0.929 | 98.8% | 0.0% | 0.0% | 7292 / 8924 | 0.0954 | 5.87 |
| SubnetMesh routing only (verify off) | 100.0% | 100.0% | 0.924 | 0.0% | 0.0% | 0.0% | 3127 / 3730 | 0.0250 | 2.72 |
| Static best-quality (no verify) | 63.3% | 63.3% | 0.846 | 0.0% | 0.0% | 0.0% | 3471 / 5337 | 0.0381 | 3.17 |
| Round-robin (no verify) | 66.7% | 66.7% | 0.782 | 0.0% | 0.0% | 0.0% | 3116 / 3627 | 0.0439 | 3.63 |
| Single subnet SN64 (no verify) | 61.7% | 61.7% | 0.768 | 0.0% | 0.0% | 0.0% | 3991 / 4737 | 0.0216 | 1.00 |

- False replacement on honest primaries: **0.0%** of steps.

## Scenario: `outage`

| Policy | Completion | Task success | Mean F1 | Verified steps | Poisoned adoption | Outlier flag rate | Latency mean / p95 (ms) | Cost mean (τ) | Distinct subnets |
|---|---|---|---|---|---|---|---|---|---|
| SubnetMesh (adaptive + verification) | 100.0% | 100.0% | 0.922 | 100.0% | 0.0% | 0.0% | 4301 / 4881 | 0.1210 | 5.98 |
| SubnetMesh routing only (verify off) | 100.0% | 100.0% | 0.922 | 0.0% | 0.0% | 0.0% | 1750 / 1976 | 0.0355 | 2.50 |
| Static best-quality (no verify) | 88.3% | 88.3% | 0.909 | 0.0% | 0.0% | 0.0% | 2168 / 2611 | 0.0410 | 3.40 |
| Round-robin (no verify) | 0.0% | 0.0% | 0.660 | 0.0% | 0.0% | 0.0% | 1556 / 1770 | 0.0406 | 2.90 |
| Single subnet SN64 (no verify) | 0.0% | 0.0% | 0.000 | 0.0% | 0.0% | 0.0% | 160 / 160 | 0.0000 | 0.00 |

- False replacement on honest primaries: **0.0%** of steps.

## Scenario: `adversarial`

| Policy | Completion | Task success | Mean F1 | Verified steps | Poisoned adoption | Outlier flag rate | Latency mean / p95 (ms) | Cost mean (τ) | Distinct subnets |
|---|---|---|---|---|---|---|---|---|---|
| SubnetMesh (adaptive + verification) | 100.0% | 100.0% | 0.931 | 99.2% | 0.0% | 23.8% | 4239 / 4738 | 0.1090 | 6.98 |
| SubnetMesh routing only (verify off) | 100.0% | 0.0% | 0.506 | 0.0% | 50.0% | 0.0% | 1465 / 1729 | 0.0237 | 2.50 |
| Static best-quality (no verify) | 91.7% | 0.0% | 0.707 | 0.0% | 24.2% | 0.0% | 2198 / 2592 | 0.0415 | 3.42 |
| Round-robin (no verify) | 98.3% | 0.0% | 0.509 | 0.0% | 49.6% | 0.0% | 1856 / 2036 | 0.0477 | 3.98 |
| Single subnet SN64 (no verify) | 95.0% | 0.0% | 0.079 | 0.0% | 98.8% | 0.0% | 1078 / 1172 | 0.0237 | 1.00 |

- Fault detection (poisoned primary → REPLACED): **100.0%** of 60 poisoned-primary steps.
- False replacement on honest primaries: **0.0%** of steps.

## Headline comparisons (measured)

- **Adversarial**: SubnetMesh poisoned adoption 0.0% vs static best-quality 24.2%; task success 100.0% vs 0.0%.
- **Outage (SN64 down)**: SubnetMesh completion 100.0% vs static best-quality 88.3%; circuit breaker and fallback keep every step answered.
- **Degraded latency**: SubnetMesh latency mean 7292 ms vs static best-quality 3471 ms.
- **Calm**: SubnetMesh task success 100.0%, latency 3969 ms vs static 2200 ms (verification adds a parallel check round).

## Case study trace — adversarial, seed 1

- Task: `task-58bc89925e` — Research the latest Bittensor inference subnet costs and summarize them in a one-page procurement brief.

| Step | Primary | Adopted | Verdict | Support | Outlier | Notes |
|---|---|---|---|---|---|---|
| s1-search | SN13 | SN13 | ACCEPTED | 2 | None | primary SN13 supported by 1 independent subnet(s) |
| s2-reason | SN64 | SN53 | REPLACED | 2 | 64 | primary SN64 outvoted by a consensus of 2 independent subnet(s); adopted SN53; SN64 flagged as outlier — trust 1.00→0.35 |
| s3-verify | SN44 | SN44 | ACCEPTED | 3 | None | primary SN44 supported by 2 independent subnet(s) |
| s4-generate | SN53 | SN53 | ACCEPTED | 2 | None | primary SN53 supported by 1 independent subnet(s); SN4 dissent flagged — trust 1.00→0.50 |
