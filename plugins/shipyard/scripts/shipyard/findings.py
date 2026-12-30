"""Pure: the findings of a review, their state across its rounds, and the verdict they give. No file or git access."""
import copy

from . import ShipyardError

ROUND_KEYS = ("summary", "plan_adherence", "coverage", "questions")


def merge(stored, answer, commit_range):
    """Return review.json with the reviewer's answer added as a new round over commit_range. stored: the current
    review, or None. The answer's new findings (N1, N2, ...) take the next R IDs. Each earlier finding in
    answer["previous"] takes the state given there; a change of state is added to its history. The round's verdict
    is the one that the findings give after the merge."""
    review = copy.deepcopy(stored) if stored else {"rounds": [], "findings": []}
    round_number = len(review["rounds"]) + 1
    start = max((int(f["id"][1:]) for f in review["findings"]), default=0)
    new_id = {f["id"]: f"R{start + i}" for i, f in enumerate(answer["findings"], 1)}
    earlier = {f["id"]: f for f in review["findings"]}
    for update in answer.get("previous", []):
        finding = earlier[update["id"]]
        if update["state"] != finding["state"]:
            finding["state"] = update["state"]
            finding["history"].append({"round": round_number, "state": update["state"],
                                       **({"by": new_id[update["by"]]} if update.get("by") else {}),
                                       "note": update.get("evidence")})
    review["findings"] += [{**copy.deepcopy(f), "id": new_id[f["id"]], "raised_in": round_number, "state": "open",
                            "history": [{"round": round_number, "state": "open"}]} for f in answer["findings"]]
    review["rounds"].append({"n": round_number, "range": commit_range,
                             **copy.deepcopy({k: answer[k] for k in ROUND_KEYS})})
    review["rounds"][-1]["verdict"] = verdict(review)
    return review


def resolve(review, finding_id, state, note):
    """Return the review with the user's decision on finding finding_id: "accepted" (an open finding, with a
    reason) or "open" (reopen an accepted finding)."""
    review = copy.deepcopy(review)
    finding = next((x for x in review["findings"] if x["id"] == finding_id), None)
    if not finding:
        raise ShipyardError(f"no finding {finding_id} in the review")
    was = "open" if state == "accepted" else "accepted"
    if finding["state"] != was:
        raise ShipyardError(f"{finding_id} is {finding['state']}, not {was}")
    if state == "accepted" and not (note or "").strip():
        raise ShipyardError(f"accepting {finding_id} needs a reason")
    finding["state"] = state
    finding["history"].append({"by": "user", "state": state, "note": note})
    return review


def reason(finding):
    """The user's reason for an accepted finding, or None."""
    return finding["history"][-1]["note"] if finding["state"] == "accepted" else None


def open_findings(review):
    return [f for f in review["findings"] if f["state"] == "open"]


def choose(review, ids, fixed_since_review):
    """(the findings to fix, the skipped ones as {id, reason}), out of the ones in ids. A finding to fix is open, and
    no commit since the review claims to fix it. They keep the order of the review."""
    chosen = [f for f in open_findings(review) if f["id"] in ids and f["id"] not in fixed_since_review]
    states = {f["id"]: f["state"] for f in review["findings"]}
    skipped = []
    for finding_id in dict.fromkeys(ids):
        state = states.get(finding_id)
        if not state:
            skipped.append({"id": finding_id, "reason": "it is not in the review"})
        elif state != "open":
            skipped.append({"id": finding_id, "reason": f"it is {state}"})
        elif finding_id in fixed_since_review:
            skipped.append({"id": finding_id, "reason": "a commit since the review already fixes it"})
    return chosen, skipped


def verdict(review):
    """The verdict of the review as it stands: from the findings still open, and the latest round's questions."""
    still = open_findings(review)
    if any(f["severity"] == "blocking" for f in still):
        return "changes_requested"
    return "approve_with_comments" if still or review["rounds"][-1]["questions"] else "approve"
