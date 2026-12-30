"""Pure: the stage file formats, their validation, and parsing of small values. No file or git access."""
import dataclasses, re
from dataclasses import dataclass, field
from typing import Annotated, Literal, Optional, Union, get_args, get_origin, get_type_hints

from . import ShipyardError

SCHEMA = {k: f"shipyard/{k}@1" for k in ("work", "plan-commits", "implement", "review", "stop", "answers", "approval",
                                         "final-checks")}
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


def load(tp, data, path):
    """Check JSON data against tp: a dataclass, list[...], Optional[...], Literal[...], Annotated[..., Match] or a
    plain type. A dataclass object takes only its fields' keys, and needs each one that has no default. Returns data
    unchanged; raises ShipyardError with the JSON path of the first problem. Raises TypeError for any other type
    form, so a format can never use one that is not checked."""
    origin, args = get_origin(tp), get_args(tp)
    if origin is Annotated:
        if not all(isinstance(m, Match) for m in args[1:]):
            raise TypeError(f"schemas.load does not support {tp}: Match is the only Annotated marker it checks")
        load(args[0], data, path)
        for m in args[1:]:
            if not m.re.fullmatch(data):
                fail(f"{path}: {data!r} does not match {m.re.pattern}")
    elif origin is Literal:
        if data not in args:
            fail(f"{path} must be one of {', '.join(map(str, args))}, not {data!r}")
    elif origin is Union:
        members = [a for a in args if a is not type(None)]
        if len(members) != 1:
            raise TypeError(f"schemas.load does not support {tp}: of the unions, only Optional[X] is supported")
        if data is not None:
            load(members[0], data, path)
    elif origin is list:
        if not isinstance(data, list):
            fail(f"{path} must be a list")
        for i, x in enumerate(data):
            load(args[0], x, f"{path}[{i}]")
    elif dataclasses.is_dataclass(tp):
        if not isinstance(data, dict):
            fail(f"{path} must be an object")
        fields, hints = {f.name: f for f in dataclasses.fields(tp)}, get_type_hints(tp, include_extras=True)
        for k in data:
            if k not in fields:
                fail(f"{path}.{k} is not a known key")
        missing = [k for k, f in fields.items() if k not in data
                   and f.default is dataclasses.MISSING and f.default_factory is dataclasses.MISSING]
        if missing:
            fail(f"{path} is missing: {', '.join(missing)}")
        for k in data:
            load(hints[k], data[k], f"{path}.{k}")
    elif origin is not None:
        raise TypeError(f"schemas.load does not support {tp}")
    elif not isinstance(data, tp) or (isinstance(data, bool) and tp is not bool):  # bool is a kind of int
        fail(f"{path} must be {tp.__name__}, not {type(data).__name__}")
    return data

def text(value):
    """Field metadata: the value that the field's template shows."""
    return {"template": value}


def template(tp, meta=None):
    """The JSON template for tp: each field's text from its metadata, else "a | b" for a Literal, one item for a
    list, the fields of a dataclass, and "..." for anything else."""
    if meta and "template" in meta:
        return meta["template"]
    origin, args = get_origin(tp), get_args(tp)
    if dataclasses.is_dataclass(tp):
        hints = get_type_hints(tp, include_extras=True)
        return {f.name: template(hints[f.name], f.metadata) for f in dataclasses.fields(tp)}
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
    rationale: str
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


@dataclass
class Entry(EntryDraft):
    id: Annotated[str, Match(r"^\d+-[a-z0-9]{4}$")]
    reviewed_by: Optional[str]  # "Name <email>", from the user's approval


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
    """What the user said about a stop. It stays after the stop is cleared, for the next agent."""
    commit: Optional[CId]
    findings: list[RId]
    reason: str
    answer: NonEmpty


@dataclass
class Answers:
    schema: Literal[SCHEMA["answers"]]
    answers: list[Answer]


@dataclass
class Approval:
    """The user's approval of the commit in progress. fingerprint: of what they approved."""
    schema: Literal[SCHEMA["approval"]]
    by: str
    fingerprint: str


@dataclass
class FinalChecks:
    """head_sha: the commit that the final checks passed on."""
    schema: Literal[SCHEMA["final-checks"]]
    head_sha: str


TEMPLATES = {"plan-commits": template(PlanCommitsDraft), "implement": template(EntryDraft),
             "review": template(ReviewAnswer)}

def fail(msg):
    raise ShipyardError(msg)


def unique_ids(items, where):
    """The IDs of items, which must not repeat."""
    seen = set()
    for i, it in enumerate(items):
        if it["id"] in seen:
            fail(f"{where}[{i}].id: {it['id']!r} is a duplicate")
        seen.add(it["id"])
    return seen


def validate_plan_commits(p):
    load(PlanCommitsDraft, p, "plan-commits")
    spec, planned = p["spec"], p["commits"]
    if not spec["outcome"] or not spec["decisions"] or not spec["acceptance"]:
        fail("plan-commits.spec needs an outcome, one or more decisions and one or more criteria")
    if not planned:
        fail("plan-commits needs one or more commits")
    d_ids = unique_ids(spec["decisions"], "plan-commits.spec.decisions")
    a_ids = unique_ids(spec["acceptance"], "plan-commits.spec.acceptance")
    unique_ids(planned, "plan-commits.commits")
    for c in planned:
        bad = [x for x in c["decisions"] if x not in d_ids] + [x for x in c["acceptance"] if x not in a_ids]
        if bad:
            fail(f"commit {c['id']} refers to unknown ids: {', '.join(bad)}")
    covered = {x for c in planned for x in c["decisions"] + c["acceptance"]}
    if (d_ids | a_ids) - covered:
        fail(f"no commit covers: {', '.join(sorted((d_ids | a_ids) - covered))}")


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


def validate_review(r, spec, planned_commits, prior=None):
    """Check the reviewer's answer. prior: the stored review that this answer adds a round to, or None."""
    previous = r.get("previous") if isinstance(r, dict) else None
    for i, p in enumerate(previous if isinstance(previous, list) else []):
        if isinstance(p, dict) and p.get("state") == "accepted":  # a hint for the reviewer, before load's generic error
            fail(f"review.previous[{i}].state: only the user can accept a finding; "
                 f"use {', '.join(get_args(ReviewerState))}")
    load(ReviewAnswer, r, "review")
    new_ids = unique_ids(r["findings"], "review.findings")
    c_ids = {c["id"] for c in planned_commits}
    for f in r["findings"]:
        if f["commit"] and f["commit"] not in c_ids:
            fail(f"finding {f['id']}: {f['commit']} is not a planned commit")
    was_open = [f["id"] for f in prior["findings"] if f["state"] == "open"] if prior else []
    seen = set()
    for p in r["previous"]:
        if p["id"] not in was_open or p["id"] in seen:
            fail(f"previous: {p['id']} is not an open finding from an earlier round, or is listed twice")
        seen.add(p["id"])
        if p["by"] and p["state"] != "superseded":
            fail(f"previous {p['id']}: by is only for superseded; set it to null")
        if p["state"] == "superseded" and not p["by"]:
            fail(f"previous: superseded {p['id']} needs by, naming the new finding (N1, ...) that replaces it")
        if p["by"] and p["by"] not in new_ids:
            fail(f"previous {p['id']}: by {p['by']} is not a new finding in this answer")
    missing = [i for i in was_open if i not in seen]
    if missing:
        fail(f"previous needs a state for each open finding from an earlier round; missing: {', '.join(missing)}")
    want, got = [x["id"] for x in spec["acceptance"]], [c["ac"] for c in r["coverage"]]
    if sorted(got) != sorted(want):
        fail(f"coverage needs one entry for each criterion: {', '.join(want)}; got {', '.join(got) or 'none'}")
    for f in r["findings"]:
        if f["ac"] and f["ac"] not in want:
            fail(f"finding {f['id']}: {f['ac']} is not a criterion in the specification")


def validate_round(review):
    """Check the latest round of a merged review against the findings that are open, or accepted, after it."""
    last, still = review["rounds"][-1], [f for f in review["findings"] if f["state"] == "open"]
    known = still + [f for f in review["findings"] if f["state"] == "accepted"]
    for c in last["coverage"]:
        sevs = {f["severity"] for f in known if f.get("ac") == c["ac"]}
        if c["met"] == "no" and "blocking" not in sevs:
            fail(f'coverage {c["ac"]} is not met, so it needs an open or accepted blocking finding with "ac": "{c["ac"]}"')
        if c["met"] == "partial" and not sevs & {"blocking", "important"}:
            fail(f'coverage {c["ac"]} is partial, so it needs an open or accepted blocking or important finding with '
                 f'"ac": "{c["ac"]}"')


def parse_checks(items, when):
    out = []
    for c in items or []:
        name, sep, cmd = c.partition("=")
        if not sep or not RE_CHECK.match(name) or not cmd.strip():
            fail(f"a check must be NAME=COMMAND, got {c!r}")
        out.append({"name": name, "cmd": cmd.strip(), "when": when})
    return out


def validate_config(cfg):
    """The checks in a parsed .shipyard.json."""
    load(Config, cfg, CONFIG)
    return [{"name": c["name"], "cmd": c["cmd"], "when": c.get("when", "commit")} for c in cfg.get("checks", [])]


def safe_url(u):
    return u if isinstance(u, str) and RE_URL.match(u) else None


def slug(title):
    s = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:40].strip("-")
    return s or "issue"
