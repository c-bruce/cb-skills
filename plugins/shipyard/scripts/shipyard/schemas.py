"""Pure: the stage file formats, their validation, and parsing of small values. No file or git access."""
import dataclasses, re
from dataclasses import dataclass, field
from typing import Annotated, Literal, Optional, Union, get_args, get_origin, get_type_hints

from . import ShipyardError

SCHEMA = {k: f"shipyard/{k}@1" for k in ("work", "plan-commits", "implement", "review", "stop", "answers")}
CONFIG = ".shipyard.json"

RE_REPO = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
RE_URL = re.compile(r"^https://github\.com/[A-Za-z0-9_.\-/]+(#[A-Za-z0-9_-]+)?$")
RE_ID = {p: re.compile(rf"^{p}\d+$") for p in ("D", "AC", "C", "R", "N")}
RE_CHECK = re.compile(r"^[\w-]+$")


class Match:
    """An Annotated marker: the string must match the pattern."""
    def __init__(self, pattern):
        self.re = re.compile(pattern)


DId, AcId, CId, RId, NId = (Annotated[str, Match(RE_ID[p].pattern)] for p in ("D", "AC", "C", "R", "N"))
NonEmpty = Annotated[str, Match(r"(?s).*\S.*")]


def load(type_form, data, path):
    """Check JSON data against type_form: a dataclass, list[...], Optional[...], Literal[...], Annotated[..., Match]
    or a plain type. A dataclass object takes only its fields' keys, and needs each one that has no default. Returns
    data unchanged; raises ShipyardError with the JSON path of the first problem. Raises TypeError for any other type
    form, so a format can never use one that is not checked."""
    origin, args = get_origin(type_form), get_args(type_form)
    if origin is Annotated:
        if not all(isinstance(m, Match) for m in args[1:]):
            raise TypeError(f"schemas.load does not support {type_form}: Match is the only Annotated marker it checks")
        load(args[0], data, path)
        for marker in args[1:]:
            if not marker.re.fullmatch(data):
                fail(f"{path}: {data!r} does not match {marker.re.pattern}")
    elif origin is Literal:
        if data not in args:
            fail(f"{path} must be one of {', '.join(map(str, args))}, not {data!r}")
    elif origin is Union:
        members = [a for a in args if a is not type(None)]
        if len(members) != 1:
            raise TypeError(f"schemas.load does not support {type_form}: of the unions, only Optional[X] is supported")
        if data is not None:
            load(members[0], data, path)
    elif origin is list:
        if not isinstance(data, list):
            fail(f"{path} must be a list")
        for i, item in enumerate(data):
            load(args[0], item, f"{path}[{i}]")
    elif dataclasses.is_dataclass(type_form):
        if not isinstance(data, dict):
            fail(f"{path} must be an object")
        fields = {f.name: f for f in dataclasses.fields(type_form)}
        hints = get_type_hints(type_form, include_extras=True)
        for key in data:
            if key not in fields:
                fail(f"{path}.{key} is not a known key")
        missing = [k for k, f in fields.items() if k not in data
                   and f.default is dataclasses.MISSING and f.default_factory is dataclasses.MISSING]
        if missing:
            fail(f"{path} is missing: {', '.join(missing)}")
        for key in data:
            load(hints[key], data[key], f"{path}.{key}")
    elif origin is not None:
        raise TypeError(f"schemas.load does not support {type_form}")
    elif not isinstance(data, type_form) or (isinstance(data, bool) and type_form is not bool):  # bool is a kind of int
        fail(f"{path} must be {type_form.__name__}, not {type(data).__name__}")
    return data

def text(value):
    """Field metadata: the value that the field's template shows."""
    return {"template": value}


def template(type_form, meta=None):
    """The JSON template for type_form: each field's text from its metadata, else "a | b" for a Literal, one item for a
    list, the fields of a dataclass, and "..." for anything else."""
    if meta and "template" in meta:
        return meta["template"]
    origin, args = get_origin(type_form), get_args(type_form)
    if dataclasses.is_dataclass(type_form):
        hints = get_type_hints(type_form, include_extras=True)
        return {f.name: template(hints[f.name], f.metadata) for f in dataclasses.fields(type_form)}
    if origin is list:
        return [template(args[0])]
    if origin is Literal:
        return " | ".join(args)
    if origin is Union:
        return template(next(a for a in args if a is not type(None)))
    return "..."


Severity = Literal["blocking", "important", "nit", "suggestion"]
Verdict = Literal["approve", "approve_with_comments", "changes_requested"]
Category = Literal["correctness", "decision", "scope", "tests", "health", "security", "other"]
ReviewerState = Literal["open", "fixed", "superseded"]  # the states a reviewer may give a finding
FindingState = Literal[(*get_args(ReviewerState), "accepted")]  # and the one only the user gives
SEV_ORDER = {k: i for i, k in enumerate(get_args(Severity))}
VERDICTS = get_args(Verdict)


@dataclass
class Check:
    name: Annotated[str, Match(RE_CHECK.pattern)]
    cmd: str
    when: Literal["commit", "final"] = "commit"


@dataclass
class Config:
    """.shipyard.json in the repo root."""
    checks: list[Check] = field(default_factory=list)


@dataclass
class Issue:
    number: int
    title: str
    url: Optional[str]
    repo: str


@dataclass
class Work:
    schema: Literal[SCHEMA["work"]]
    issue: Issue
    base: str
    branch: str
    checks: list[Check]


@dataclass
class Decision:
    id: DId = field(metadata=text("D1"))
    decision: str
    why: str
    rejected: Optional[str] = field(metadata=text("Alternatives not accepted, or null"))


@dataclass
class Criterion:
    id: AcId = field(metadata=text("AC1"))
    criterion: str
    test: str = field(metadata=text("The test that proves it, e.g. file > test name"))


@dataclass
class Spec:
    outcome: str = field(metadata=text("One sentence: what is true when the issue is complete."))
    decisions: list[Decision]
    acceptance: list[Criterion]
    out_of_scope: list[str]
    risks: list[str]


@dataclass
class PlannedCommit:
    id: CId = field(metadata=text("C1"))
    title: str
    why: str
    files: list[str] = field(metadata=text(["path"]))
    decisions: list[DId] = field(metadata=text(["D1"]))
    acceptance: list[AcId] = field(metadata=text(["AC1"]))
    tdd: Annotated[str, Match(r"^(expected|n/a:.+)$")] = field(metadata=text("expected | n/a: <reason>"))


@dataclass
class PlanCommitsDraft:
    spec: Spec
    commits: list[PlannedCommit]


@dataclass
class PlanCommits(PlanCommitsDraft):
    schema: Literal[SCHEMA["plan-commits"]]
    approved: bool


@dataclass
class Deviation:
    impact: Literal["minor", "flag"]
    what: NonEmpty
    why: NonEmpty


@dataclass
class EntryDraft:
    """What implement records about one commit. It holds nothing that git knows, such as the SHA: an amend or a
    rebase would put it out of date."""
    planned_commit: Optional[CId] = field(metadata=text("C1, or null for a fix commit"))
    fixes: list[Annotated[str, Match(r"^(R\d+|check [\w-]+)$")]] = field(
        metadata=text(["R1 or check <name>, for a fix commit only"]))
    tdd: Optional[Annotated[str, Match(r"^(red-seen|n/a:.*\S.*)$")]] = field(
        metadata=text("red-seen | n/a: <reason> | null when it fixes only checks"))
    deviations: list[Deviation]
    reviewed_by: Optional[str] = field(metadata=text("Name <email>, or null"))


@dataclass
class Entry(EntryDraft):
    id: Annotated[str, Match(r"^\d+-[a-z0-9]{4}$")]


@dataclass
class Implement:
    schema: Literal[SCHEMA["implement"]]
    entries: list[Entry]


@dataclass
class Coverage:
    ac: AcId = field(metadata=text("AC1"))
    met: Literal["yes", "partial", "no"]
    evidence: str


@dataclass
class NewFinding:
    id: NId = field(metadata=text("N1, N2, ... for each new finding"))
    severity: Severity
    category: Category
    file: Optional[str] = field(metadata=text("path"))
    line: Optional[int] = field(metadata=text(0))
    commit: Optional[CId] = field(metadata=text("C1 or null"))
    ac: Optional[AcId] = field(metadata=text("AC1 or null"))
    finding: str
    evidence: str
    suggestion: Optional[str]


@dataclass
class Previous:
    id: RId = field(metadata=text("R1"))
    state: ReviewerState
    by: Optional[NId] = field(metadata=text("N1 if superseded, else null"))
    evidence: str


@dataclass
class ReviewAnswer:
    """The reviewer's answer: one round. The script works out its verdict."""
    summary: str = field(metadata=text("Two or three sentences."))
    plan_adherence: str = field(metadata=text("One or two sentences."))
    coverage: list[Coverage]
    findings: list[NewFinding]
    previous: list[Previous]
    questions: list[str] = field(metadata=text(["Decisions that only the user can make."]))


@dataclass
class Range:
    base_sha: str
    head_sha: str


@dataclass
class Round:
    n: int
    range: Range
    verdict: Verdict
    summary: str
    plan_adherence: str
    coverage: list[Coverage]
    questions: list[str]


@dataclass
class History:
    state: FindingState
    round: Optional[int] = None
    by: Optional[Annotated[str, Match(r"^(R\d+|user)$")]] = None
    note: Optional[str] = None


@dataclass
class Finding(NewFinding):
    id: RId
    raised_in: int
    state: FindingState
    history: list[History]


@dataclass
class Review:
    """review.json: the rounds of the review, and every finding with its state."""
    schema: Literal[SCHEMA["review"]]
    rounds: list[Round]
    findings: list[Finding]


@dataclass
class Stop:
    schema: Literal[SCHEMA["stop"]]
    commit: Optional[CId]
    reason: str
    head_sha: str
    findings: list[RId]  # the findings that a fix run stopped on


@dataclass
class Answer:
    """What the user said about a stop. It stays after the stop is cleared, for later runs."""
    commit: Optional[CId]
    findings: list[RId]
    reason: str
    answer: NonEmpty


@dataclass
class Answers:
    schema: Literal[SCHEMA["answers"]]
    answers: list[Answer]


TEMPLATES = {"plan-commits": template(PlanCommitsDraft), "implement": template(EntryDraft),
             "review": template(ReviewAnswer)}

def fail(message):
    raise ShipyardError(message)


def unique_ids(items, where):
    """The IDs of items, which must not repeat."""
    seen = set()
    for i, item in enumerate(items):
        if item["id"] in seen:
            fail(f"{where}[{i}].id: {item['id']!r} is a duplicate")
        seen.add(item["id"])
    return seen


def validate_plan_commits(plan_commits):
    load(PlanCommitsDraft, plan_commits, "plan-commits")
    spec, planned = plan_commits["spec"], plan_commits["commits"]
    if not spec["outcome"] or not spec["decisions"] or not spec["acceptance"]:
        fail("plan-commits.spec needs an outcome, one or more decisions and one or more criteria")
    if not planned:
        fail("plan-commits needs one or more commits")
    decision_ids = unique_ids(spec["decisions"], "plan-commits.spec.decisions")
    criterion_ids = unique_ids(spec["acceptance"], "plan-commits.spec.acceptance")
    unique_ids(planned, "plan-commits.commits")
    for planned_commit in planned:
        bad = [x for x in planned_commit["decisions"] if x not in decision_ids]
        bad += [x for x in planned_commit["acceptance"] if x not in criterion_ids]
        if bad:
            fail(f"commit {planned_commit['id']} refers to unknown ids: {', '.join(bad)}")
    covered = {x for c in planned for x in c["decisions"] + c["acceptance"]}
    if (decision_ids | criterion_ids) - covered:
        fail(f"no commit covers: {', '.join(sorted((decision_ids | criterion_ids) - covered))}")


def validate_entry(entry, planned_commits, review, final_checks):
    """Check a draft entry. planned_commits: the list in plan-commits.json. review: the stored
    review, or None. final_checks: the names of the final checks."""
    load(EntryDraft, entry, "entry")
    if bool(entry["planned_commit"]) == bool(entry["fixes"]):
        fail("an entry needs either planned_commit or fixes: it is for a planned commit or for a fix commit")
    if entry["planned_commit"] and entry["planned_commit"] not in {c["id"] for c in planned_commits}:
        fail(f"entry.planned_commit: {entry['planned_commit']} is not a planned commit")
    findings = {f["id"] for f in review["findings"]} if review else set()
    checks = {f"check {name}" for name in final_checks}
    for fix in entry["fixes"]:
        if fix not in findings | checks:
            fail(f"entry.fixes: {fix} is neither a finding in review.json nor a final check in work.json")
    if entry["tdd"] is None and not (entry["fixes"] and checks.issuperset(entry["fixes"])):
        fail("entry.tdd may be null only when the entry fixes only checks")


def validate_review(review, spec, planned_commits, prior=None):
    """Check the reviewer's answer. prior: the stored review that this answer adds a round to, or None."""
    previous = review.get("previous") if isinstance(review, dict) else None
    for i, update in enumerate(previous if isinstance(previous, list) else []):
        # a hint for the reviewer, before load's generic error
        if isinstance(update, dict) and update.get("state") == "accepted":
            fail(f"review.previous[{i}].state: only the user can accept a finding; "
                 f"use {', '.join(get_args(ReviewerState))}")
    load(ReviewAnswer, review, "review")
    new_ids = unique_ids(review["findings"], "review.findings")
    commit_ids = {c["id"] for c in planned_commits}
    for finding in review["findings"]:
        if finding["commit"] and finding["commit"] not in commit_ids:
            fail(f"finding {finding['id']}: {finding['commit']} is not a planned commit")
    was_open = [f["id"] for f in prior["findings"] if f["state"] == "open"] if prior else []
    seen = set()
    for update in review["previous"]:
        if update["id"] not in was_open or update["id"] in seen:
            fail(f"previous: {update['id']} is not an open finding from an earlier round, or is listed twice")
        seen.add(update["id"])
        if update["by"] and update["state"] != "superseded":
            fail(f"previous {update['id']}: by is only for superseded; set it to null")
        if update["state"] == "superseded" and not update["by"]:
            fail(f"previous: superseded {update['id']} needs by, naming the new finding (N1, ...) that replaces it")
        if update["by"] and update["by"] not in new_ids:
            fail(f"previous {update['id']}: by {update['by']} is not a new finding in this answer")
    missing = [i for i in was_open if i not in seen]
    if missing:
        fail(f"previous needs a state for each open finding from an earlier round; missing: {', '.join(missing)}")
    want, got = [x["id"] for x in spec["acceptance"]], [c["ac"] for c in review["coverage"]]
    if sorted(got) != sorted(want):
        fail(f"coverage needs one entry for each criterion: {', '.join(want)}; got {', '.join(got) or 'none'}")
    for finding in review["findings"]:
        if finding["ac"] and finding["ac"] not in want:
            fail(f"finding {finding['id']}: {finding['ac']} is not a criterion in the specification")


def validate_round(review):
    """Check the latest round of a merged review against the findings that are open, or accepted, after it."""
    last, still = review["rounds"][-1], [f for f in review["findings"] if f["state"] == "open"]
    known = still + [f for f in review["findings"] if f["state"] == "accepted"]
    for coverage in last["coverage"]:
        severities = {f["severity"] for f in known if f.get("ac") == coverage["ac"]}
        if coverage["met"] == "no" and "blocking" not in severities:
            fail(f'coverage {coverage["ac"]} is not met, so it needs an open or accepted blocking finding with '
                 f'"ac": "{coverage["ac"]}"')
        if coverage["met"] == "partial" and not severities & {"blocking", "important"}:
            fail(f'coverage {coverage["ac"]} is partial, so it needs an open or accepted blocking or important '
                 f'finding with "ac": "{coverage["ac"]}"')


def parse_checks(items, when):
    out = []
    for check in items or []:
        name, sep, cmd = check.partition("=")
        if not sep or not RE_CHECK.match(name) or not cmd.strip():
            fail(f"a check must be NAME=COMMAND, got {check!r}")
        out.append({"name": name, "cmd": cmd.strip(), "when": when})
    return out


def validate_config(config):
    """The checks in a parsed .shipyard.json."""
    load(Config, config, CONFIG)
    return [{"name": c["name"], "cmd": c["cmd"], "when": c.get("when", "commit")} for c in config.get("checks", [])]


def safe_url(url):
    return url if isinstance(url, str) and RE_URL.match(url) else None


def slug(title):
    result = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:40].strip("-")
    return result or "issue"
