"""Evals: measure what an agent actually does on representative tasks.

    suite = EvalSuite("triage", load_cases("evals/cases.jsonl"))
    report = await suite.run(agent, concurrency=4)
    report.save("eval-reports/")
    report.assert_pass_rate(0.9)

A case is a prompt plus graders. Deterministic graders (``contains``,
``tool_called``, ``field_equals``, ``max_cost`` ...) come first; reach for
``llm_judge`` only for qualities code cannot check. Run real evals sparingly:
each case is a billed model run.

Case file format (JSONL, one case per line)::

    {"id": "refund-1", "prompt": "...", "tags": ["refund"],
     "expect": {"contains": ["refund"], "tool_called": ["lookup_order"],
                "output": {"category": "billing"}, "max_cost_usd": 0.05,
                "judge": "Response is polite and names the next step."}}
"""

from __future__ import annotations

import asyncio
import json
import re
import statistics
import time
from collections.abc import Awaitable, Callable
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

from .result import AgentResult

if TYPE_CHECKING:
    from .agent import Agent


@dataclass
class Grade:
    name: str
    passed: bool
    score: float = 0.0
    detail: str = ""

    def __post_init__(self) -> None:
        if self.score == 0.0 and self.passed:
            self.score = 1.0


Grader = Callable[["EvalCase", AgentResult], "Grade | Awaitable[Grade]"]


@dataclass
class EvalCase:
    id: str
    prompt: str
    graders: list[Grader] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)


# -- graders -----------------------------------------------------------------
def contains(*needles: str, case_sensitive: bool = False) -> Grader:
    def grade(case, r):
        hay = r.text if case_sensitive else r.text.lower()
        missing = [n for n in needles if (n if case_sensitive else n.lower()) not in hay]
        return Grade("contains", not missing, detail=f"missing: {missing}" if missing else "")

    return grade


def not_contains(*needles: str, case_sensitive: bool = False) -> Grader:
    def grade(case, r):
        hay = r.text if case_sensitive else r.text.lower()
        found = [n for n in needles if (n if case_sensitive else n.lower()) in hay]
        return Grade("not_contains", not found, detail=f"found: {found}" if found else "")

    return grade


def matches(pattern: str, flags: int = re.IGNORECASE | re.DOTALL) -> Grader:
    rx = re.compile(pattern, flags)

    def grade(case, r):
        return Grade("matches", bool(rx.search(r.text)), detail=pattern)

    return grade


def tool_called(*names: str) -> Grader:
    def grade(case, r):
        missing = [n for n in names if not r.called(n)]
        return Grade("tool_called", not missing, detail=f"not called: {missing}; called: {r.tool_names}" if missing else "")

    return grade


def tool_not_called(*names: str) -> Grader:
    def grade(case, r):
        hit = [n for n in names if r.called(n)]
        return Grade("tool_not_called", not hit, detail=f"called: {hit}" if hit else "")

    return grade


def field_equals(expected: dict[str, Any]) -> Grader:
    """Compare fields of the structured output (``AgentSpec.output_schema``).
    Dotted keys reach into nested objects: ``{"customer.tier": "gold"}``."""

    def lookup(obj: Any, dotted: str) -> Any:
        for part in dotted.split("."):
            obj = obj.get(part) if isinstance(obj, dict) else None
        return obj

    def grade(case, r):
        out = r.structured_output
        if not isinstance(out, dict):
            return Grade("field_equals", False, detail="no structured output")
        wrong = {k: lookup(out, k) for k, v in expected.items() if lookup(out, k) != v}
        return Grade(
            "field_equals",
            not wrong,
            score=1 - len(wrong) / max(len(expected), 1),
            detail=f"got {wrong}, want { {k: expected[k] for k in wrong} }" if wrong else "",
        )

    return grade


def no_error() -> Grader:
    def grade(case, r):
        return Grade("no_error", not r.is_error, detail="; ".join(r.errors))

    return grade


def max_cost(usd: float) -> Grader:
    def grade(case, r):
        cost = r.cost_usd or 0.0
        return Grade("max_cost", cost <= usd, detail=f"${cost:.4f} (limit ${usd})")

    return grade


def max_turns(n: int) -> Grader:
    def grade(case, r):
        return Grade("max_turns", r.num_turns <= n, detail=f"{r.num_turns} turns (limit {n})")

    return grade


JUDGE_SCHEMA = {
    "type": "object",
    "properties": {
        "reasoning": {"type": "string"},
        "score": {"type": "number", "minimum": 0, "maximum": 1},
        "passed": {"type": "boolean"},
    },
    "required": ["reasoning", "score", "passed"],
    "additionalProperties": False,
}

JUDGE_INSTRUCTIONS = """You grade an AI agent's response against a rubric.
Read the task, the response and the rubric. Judge only what the rubric asks.
Give a score from 0 to 1 and pass only if the response fully meets the rubric.
Explain your reasoning briefly before the score."""


def llm_judge(rubric: str, judge: "Agent | None" = None) -> Grader:
    """Grade with a model. ``judge`` defaults to a tool-less agent using the
    same provider and model as the agent under test."""

    async def grade(case, r):
        nonlocal judge
        if judge is None:
            from .agent import Agent, AgentSpec

            judge = Agent(
                AgentSpec(name="eval-judge", instructions=JUDGE_INSTRUCTIONS, output_schema=JUDGE_SCHEMA, guardrails=False)
            )
        prompt = (
            f"<task>\n{case.prompt}\n</task>\n\n<response>\n{r.text}\n</response>\n\n"
            f"<tools_called>{r.tool_names}</tools_called>\n\n<rubric>\n{rubric}\n</rubric>"
        )
        verdict = await judge.run(prompt)
        out = verdict.structured_output if isinstance(verdict.structured_output, dict) else {}
        if not out:
            return Grade("llm_judge", False, detail=f"judge gave no verdict: {verdict.text[:200]}")
        return Grade("llm_judge", bool(out.get("passed")), float(out.get("score", 0)), out.get("reasoning", ""))

    return grade


# -- loading -----------------------------------------------------------------
def graders_from_expect(expect: dict[str, Any]) -> list[Grader]:
    def as_list(v):
        return [v] if isinstance(v, str) else list(v)

    g: list[Grader] = [no_error()]
    if "contains" in expect:
        g.append(contains(*as_list(expect["contains"])))
    if "not_contains" in expect:
        g.append(not_contains(*as_list(expect["not_contains"])))
    if "regex" in expect:
        g.append(matches(expect["regex"]))
    if "tool_called" in expect:
        g.append(tool_called(*as_list(expect["tool_called"])))
    if "tool_not_called" in expect:
        g.append(tool_not_called(*as_list(expect["tool_not_called"])))
    if "output" in expect:
        g.append(field_equals(expect["output"]))
    if "max_cost_usd" in expect:
        g.append(max_cost(float(expect["max_cost_usd"])))
    if "max_turns" in expect:
        g.append(max_turns(int(expect["max_turns"])))
    if "judge" in expect:
        g.append(llm_judge(expect["judge"]))
    return g


def load_cases(path: str | Path) -> list[EvalCase]:
    cases = []
    for n, line in enumerate(Path(path).read_text().splitlines(), 1):
        if not line.strip() or line.lstrip().startswith("//"):
            continue
        raw = json.loads(line)
        cases.append(
            EvalCase(
                id=raw.get("id", f"case-{n}"),
                prompt=raw["prompt"],
                graders=graders_from_expect(raw.get("expect", {})),
                tags=raw.get("tags", []),
                metadata=raw.get("metadata", {}),
            )
        )
    return cases


# -- running -----------------------------------------------------------------
@dataclass
class CaseResult:
    case_id: str
    trial: int
    passed: bool
    score: float
    grades: list[Grade]
    output: str
    tool_calls: list[str]
    cost_usd: float
    latency_s: float
    error: str = ""
    tags: list[str] = field(default_factory=list)


@dataclass
class EvalReport:
    suite: str
    agent: str
    model: str
    results: list[CaseResult]
    started_at: float

    @property
    def pass_rate(self) -> float:
        return sum(r.passed for r in self.results) / len(self.results) if self.results else 0.0

    @property
    def mean_score(self) -> float:
        return statistics.fmean(r.score for r in self.results) if self.results else 0.0

    @property
    def total_cost_usd(self) -> float:
        return sum(r.cost_usd for r in self.results)

    @property
    def p50_latency_s(self) -> float:
        return statistics.median(r.latency_s for r in self.results) if self.results else 0.0

    def failures(self) -> list[CaseResult]:
        return [r for r in self.results if not r.passed]

    def by_tag(self) -> dict[str, float]:
        tags: dict[str, list[bool]] = {}
        for r in self.results:
            for t in r.tags:
                tags.setdefault(t, []).append(r.passed)
        return {t: sum(v) / len(v) for t, v in sorted(tags.items())}

    def summary(self) -> str:
        return (
            f"{self.suite} [{self.agent} @ {self.model}]: "
            f"{sum(r.passed for r in self.results)}/{len(self.results)} passed "
            f"({self.pass_rate:.0%}), mean score {self.mean_score:.2f}, "
            f"cost ${self.total_cost_usd:.4f}, p50 {self.p50_latency_s:.1f}s"
        )

    def to_markdown(self) -> str:
        lines = [f"# Eval: {self.suite}", "", self.summary(), ""]
        if self.by_tag():
            lines += ["| tag | pass rate |", "|---|---|"]
            lines += [f"| {t} | {p:.0%} |" for t, p in self.by_tag().items()]
            lines.append("")
        lines += ["| case | trial | pass | score | cost | latency | detail |", "|---|---|---|---|---|---|---|"]
        for r in self.results:
            detail = r.error or "; ".join(f"{g.name}: {g.detail}" for g in r.grades if not g.passed)
            detail = detail.replace("|", "\\|").replace("\n", " ")[:200]
            lines.append(
                f"| {r.case_id} | {r.trial} | {'✅' if r.passed else '❌'} | {r.score:.2f} | "
                f"${r.cost_usd:.4f} | {r.latency_s:.1f}s | {detail} |"
            )
        return "\n".join(lines) + "\n"

    def to_dict(self) -> dict[str, Any]:
        return {
            "suite": self.suite,
            "agent": self.agent,
            "model": self.model,
            "started_at": self.started_at,
            "pass_rate": self.pass_rate,
            "mean_score": self.mean_score,
            "total_cost_usd": self.total_cost_usd,
            "results": [asdict(r) for r in self.results],
        }

    def save(self, directory: str | Path = "eval-reports") -> Path:
        d = Path(directory)
        d.mkdir(parents=True, exist_ok=True)
        stem = d / f"{self.suite}-{time.strftime('%Y%m%d-%H%M%S', time.localtime(self.started_at))}"
        stem.with_suffix(".json").write_text(json.dumps(self.to_dict(), indent=2, default=str))
        stem.with_suffix(".md").write_text(self.to_markdown())
        return stem.with_suffix(".md")

    def assert_pass_rate(self, minimum: float) -> None:
        if self.pass_rate < minimum:
            failed = ", ".join(f"{r.case_id}#{r.trial}" for r in self.failures())
            raise AssertionError(f"{self.summary()} is below {minimum:.0%}. Failed: {failed}")


@dataclass
class EvalSuite:
    name: str
    cases: list[EvalCase]

    def filter(self, tag: str) -> "EvalSuite":
        return EvalSuite(f"{self.name}[{tag}]", [c for c in self.cases if tag in c.tags])

    async def run(self, agent: "Agent", *, concurrency: int = 4, trials: int = 1) -> EvalReport:
        """Run every case ``trials`` times. Several trials expose flaky
        behaviour that a single pass hides."""
        sem = asyncio.Semaphore(concurrency)
        started = time.time()

        async def one(case: EvalCase, trial: int) -> CaseResult:
            async with sem:
                t0 = time.perf_counter()
                try:
                    result = await agent.run(case.prompt)
                except Exception as exc:  # a crashed run is a failed case, not a crashed suite
                    return CaseResult(case.id, trial, False, 0.0, [], "", [], 0.0,
                                      time.perf_counter() - t0, f"{type(exc).__name__}: {exc}", case.tags)
                latency = time.perf_counter() - t0
                grades = []
                for g in case.graders:
                    try:
                        out = g(case, result)
                        grades.append(await out if asyncio.iscoroutine(out) else out)
                    except Exception as exc:
                        grades.append(Grade(getattr(g, "__name__", "grader"), False, detail=f"grader error: {exc}"))
                passed = all(g.passed for g in grades)
                score = statistics.fmean(g.score for g in grades) if grades else float(passed)
                return CaseResult(case.id, trial, passed, score, grades, result.text, result.tool_names,
                                  result.cost_usd or 0.0, latency, "", case.tags)

        results = await asyncio.gather(*(one(c, t) for c in self.cases for t in range(1, trials + 1)))
        return EvalReport(self.name, agent.name, agent.config.resolved_model(), list(results), started)
