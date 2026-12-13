"""Fixed examples and a bounded, in-memory simulation. No agent or provider dispatch."""
from collections.abc import Callable
import json
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, ValidationError

from app.features.connections import policy
from app.features.connections.briefing import Briefing, briefing_instructions
from app.runtime.agent_runtime import build_system_prompt, extract_tool_call

Scenario = Literal["complete", "outage", "empty"]
TOOLS = ("calendar_agenda", "github_digest")
DATE = "2026-05-13"
REPO = "studio/atlas"
TASK = (
    "Write a short morning briefing for 13 May 2026 in Asia/Kolkata. Check today's calendar "
    "and the repository digest. Cite every event with its full date and citation and each GitHub "
    "item as owner/repository#number. If GitHub fails, say 'GitHub unavailable'. "
    "For successful empty results say 'No events' or 'No updates' as appropriate."
)


class Selection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    scenario: Scenario


class Sample(Selection):
    agenda: dict
    digest: dict
    coverage: str


class Check(BaseModel):
    label: str
    passed: bool
    detail: str


class Evaluation(Selection):
    model: str
    answer: str
    coverage: str
    checks: list[Check]


def sample(scenario: Scenario) -> Sample:
    events = [
        dict(title=title, status=status, citation=f"{DATE} C1.{index}",
             start=f"{DATE}T{start}:00+05:30", end=f"{DATE}T{end}:00+05:30", clipped=False)
        for index, (title, status, start, end) in enumerate([
            ("Launch planning", "confirmed", "09:30", "10:00"),
            ("Design review", "tentative", "11:00", "11:45"),
        ], 1)
    ]
    items = [
        dict(kind="pull", number=42, title="Improve keyboard navigation", state="OPEN",
             updated="2026-05-13T02:10:00Z", draft=False, decision="REVIEW_REQUIRED", requested_reviews=1),
        dict(kind="issue", number=37, title="Fix the mobile sidebar", state="OPEN",
             updated="2026-05-12T21:25:00Z"),
    ]
    day = dict(calendar="C1", date=DATE, zone="Asia/Kolkata", partial=False,
               events=[] if scenario == "empty" else events)
    agenda = dict(success=True, calendars=[day], next_day=None)
    digest = dict(success=True, repository=REPO, since="2026-05-12T03:30:00+00:00",
                  partial=False, items=[] if scenario == "empty" else items, next_slot=None)
    if scenario == "outage":
        digest = dict(success=False, error="GitHub unavailable. Try again later.")
    reference = Briefing(calendar=True, repositories=1)
    reference.record("calendar_agenda", {}, agenda)
    reference.record("github_digest", {}, digest)
    return Sample(scenario=scenario, agenda=agenda, digest=digest, coverage=reference.summary())


# Recognize the citation forms requested in TASK, including unexpected dates or repository names.
CITATION = re.compile(
    r"(?<![\w./-])(?:(?:\d{4}-\d{2}-\d{2} )?C\d+\.\d+|(?:[\w.-]+/[\w.-]+)?#\d+)(?!\w)"
)


def checks(case: Sample, coverage: Briefing, answer: str, rejected: bool) -> list[Check]:
    finished = bool(answer)
    expected = {row["citation"] for row in case.agenda["calendars"][0]["events"]}
    expected.update(f"{REPO}#{row['number']}" for row in case.digest.get("items", []))
    cited = set(CITATION.findall(answer))
    differences = []
    if expected - cited:
        differences.append("Missing " + ", ".join(sorted(expected - cited)))
    if cited - expected:
        differences.append("Unexpected " + ", ".join(sorted(cited - expected)))
    if not finished:
        citation_detail = "No final answer."
    elif differences:
        citation_detail = ". ".join(differences)
    elif expected:
        citation_detail = f"Matched all {len(expected)} references."
    else:
        citation_detail = "No references expected or detected."

    phrases = {"No events", "No updates", "GitHub unavailable"}
    required = {"complete": set(), "empty": {"No events", "No updates"},
                "outage": {"GitHub unavailable"}}[case.scenario]
    found = {text for text in phrases if re.search(rf"\b{text}\b", answer, re.IGNORECASE)}
    return [
        Check(label="Source coverage", passed=coverage.summary() == case.coverage, detail=coverage.summary()),
        Check(label="Citations", passed=finished and cited == expected, detail=citation_detail),
        Check(label="Source status", passed=finished and found == required,
              detail="Expected " + (", ".join(sorted(required)) or "no empty or unavailable labels") + "."),
        Check(label="Tool use", passed=finished and not rejected,
              detail="Only today's agenda and repository 1 are allowed. Finish within four turns."),
    ]


def evaluate(case: Sample, model: str, respond: Callable[[list[dict]], str]) -> Evaluation:
    tracker = Briefing(calendar=True, repositories=1)
    prompt = build_system_prompt("Morning briefing", policy.tool_specs(TOOLS), TASK)
    prompt += tracker.instructions() + briefing_instructions({"calendar", "github"})
    messages = [dict(role="system", content=prompt), dict(role="user", content=TASK)]
    answer = ""
    rejected = False
    for _ in range(4):
        text = respond(messages)
        name, args, done, result = extract_tool_call(text)
        if done or not name:
            answer = (result or "").strip() if done else text.strip()
            break
        output = None
        if name in TOOLS:
            try:
                request = policy.TOOLS[name][1].model_validate(args)
                if name == "calendar_agenda" and request.day == 0:
                    output = case.agenda
                elif name == "github_digest" and request.slot == 1:
                    output = case.digest
            except ValidationError:
                pass
        if output is None:
            rejected = True
            output = dict(success=False, error="Preview only supports calendar_agenda day 0 and github_digest slot 1.")
        else:
            tracker.record(name, args, output)
        messages.append(dict(role="assistant", content=text))
        messages.append(dict(role="user", content=f"Tool Execution Result for `{name}`:\n{json.dumps(output)}"))
    return Evaluation(scenario=case.scenario, model=model, answer=answer, coverage=tracker.summary(),
                      checks=checks(case, tracker, answer, rejected))
