"""Pure: the findings of a review, their state across its rounds, and the verdict they give. No file or git access."""
import copy

ROUND_KEYS = ("verdict", "summary", "plan_fidelity", "coverage", "questions")


def merge(stored, answer, rng):
    """Return review.json with the reviewer's answer as a new round over rng. stored: the current review, or None.
    For now each review starts again at round 1."""
    n = 1
    findings = [{**copy.deepcopy(f), "raised_in": n, "state": "open", "history": [{"round": n, "state": "open"}]}
                for f in answer["findings"]]
    return {"rounds": [{"n": n, "range": rng, **copy.deepcopy({k: answer[k] for k in ROUND_KEYS})}],
            "findings": findings}


def open_findings(review):
    return [f for f in review["findings"] if f["state"] == "open"]


def verdict(review):
    """The verdict of the review as it stands: from the findings still open, and the latest round's questions."""
    still = open_findings(review)
    if any(f["severity"] == "blocking" for f in still):
        return "changes_requested"
    return "approve_with_comments" if still or review["rounds"][-1]["questions"] else "approve"
