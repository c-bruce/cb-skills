"""Pure: the findings of a review, their state across its rounds, and the verdict they give. No file or git access."""
import copy

from . import ShipyardError

ROUND_KEYS = ("summary", "plan_adherence", "coverage", "questions")


def merge(stored, answer, rng):
    """Return review.json with the reviewer's answer added as a new round over rng. stored: the current review, or
    None. The answer's new findings (N1, N2, ...) take the next R IDs. Each earlier finding in answer["previous"]
    takes the state given there; a change of state is added to its history. The round's verdict is the one that the
    findings give after the merge."""
    review = copy.deepcopy(stored) if stored else {"rounds": [], "findings": []}
    n = len(review["rounds"]) + 1
    start = max((int(f["id"][1:]) for f in review["findings"]), default=0)
    new_id = {f["id"]: f"R{start + i}" for i, f in enumerate(answer["findings"], 1)}
    earlier = {f["id"]: f for f in review["findings"]}
    for p in answer.get("previous", []):
        f = earlier[p["id"]]
        if p["state"] != f["state"]:
            f["state"] = p["state"]
            f["history"].append({"round": n, "state": p["state"], **({"by": new_id[p["by"]]} if p.get("by") else {}),
                                 "note": p.get("evidence")})
    review["findings"] += [{**copy.deepcopy(f), "id": new_id[f["id"]], "raised_in": n, "state": "open",
                            "history": [{"round": n, "state": "open"}]} for f in answer["findings"]]
    review["rounds"].append({"n": n, "range": rng, **copy.deepcopy({k: answer[k] for k in ROUND_KEYS})})
    review["rounds"][-1]["verdict"] = verdict(review)
    return review


def resolve(review, fid, state, note):
    """Return the review with the user's decision on finding fid: "accepted" (an open finding, with a reason) or
    "open" (reopen an accepted finding)."""
    review = copy.deepcopy(review)
    f = next((x for x in review["findings"] if x["id"] == fid), None)
    if not f:
        raise ShipyardError(f"no finding {fid} in the review")
    was = "open" if state == "accepted" else "accepted"
    if f["state"] != was:
        raise ShipyardError(f"{fid} is {f['state']}, not {was}")
    if state == "accepted" and not (note or "").strip():
        raise ShipyardError(f"accepting {fid} needs a reason")
    f["state"] = state
    f["history"].append({"by": "user", "state": state, "note": note})
    return review


def reason(f):
    """The user's reason for an accepted finding, or None."""
    return f["history"][-1]["note"] if f["state"] == "accepted" else None


def open_findings(review):
    return [f for f in review["findings"] if f["state"] == "open"]


def choose(review, ids, fixed_since_review):
    """(the findings to fix, the skipped ones as {id, reason}), out of the ones in ids. A finding to fix is open, and
    no commit since the review claims to fix it. They keep the order of the review."""
    chosen = [f for f in open_findings(review) if f["id"] in ids and f["id"] not in fixed_since_review]
    states = {f["id"]: f["state"] for f in review["findings"]}
    skipped = []
    for i in dict.fromkeys(ids):
        state = states.get(i)
        if not state:
            skipped.append({"id": i, "reason": "it is not in the review"})
        elif state != "open":
            skipped.append({"id": i, "reason": f"it is {state}"})
        elif i in fixed_since_review:
            skipped.append({"id": i, "reason": "a commit since the review already fixes it"})
    return chosen, skipped


def verdict(review):
    """The verdict of the review as it stands: from the findings still open, and the latest round's questions."""
    still = open_findings(review)
    if any(f["severity"] == "blocking" for f in still):
        return "changes_requested"
    return "approve_with_comments" if still or review["rounds"][-1]["questions"] else "approve"
