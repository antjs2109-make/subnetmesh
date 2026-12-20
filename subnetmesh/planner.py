"""Deterministic task planner.

Maps a natural-language task to a short pipeline of capability steps.  Keyword
cues decide whether the plan needs a search step and/or a scoring/forecast step;
every plan ends with reason → verify → generate so that at least four distinct
subnet commodities (and cross-subnet verification) are exercised.
"""

from __future__ import annotations

from subnetmesh.models import Capability, StepSpec

SEARCH_HINTS = (
    "search",
    "find",
    "latest",
    "news",
    "research",
    "compare",
    "lookup",
    "brief",
    "조사",
    "찾",
    "검색",
    "최신",
    "뉴스",
    "비교",
    "알아봐",
)
SCORE_HINTS = (
    "score",
    "predict",
    "forecast",
    "risk",
    "probability",
    "rank",
    "outlook",
    "점수",
    "예측",
    "전망",
    "확률",
    "위험",
    "평가",
)


def make_plan(task: str) -> list[StepSpec]:
    text = task.strip()
    lowered = text.lower()
    steps: list[StepSpec] = []

    def add(cap: Capability, title: str, objective: str) -> None:
        idx = len(steps)
        steps.append(
            StepSpec(
                step_id=f"s{idx + 1}-{cap.value}",
                index=idx,
                capability=cap,
                title=title,
                objective=objective,
            )
        )

    if any(hint in lowered for hint in SEARCH_HINTS):
        add(Capability.SEARCH, "Gather evidence", f"Collect sources and facts for: {text}")
    if any(hint in lowered for hint in SCORE_HINTS):
        add(Capability.SCORE, "Score / forecast", f"Score and forecast the key quantities in: {text}")
    add(Capability.REASON, "Reason over evidence", f"Analyse and synthesise findings for: {text}")
    add(Capability.VERIFY, "Cross-check claims", f"Verify the claims that will answer: {text}")
    add(Capability.GENERATE, "Compose final response", f"Write the final answer to: {text}")
    return steps
