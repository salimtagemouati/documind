"""Grade documind-answers-v3: what was shown to the reader, and whether it was safe to show.

Uses the frozen fact matching of ``grade.py``. A reply that shows any answer counts as presented,
whatever its status, so an implementation cannot improve its numbers by relabelling. Coverage and
false abstention are reported beside the error rates, so it cannot improve them by refusing either.
"""
from grade import fold, has_fact, percentile

PRESENTED = {"answered", "extractive_fallback", "conflicting_evidence", "needs_clarification"}


def grade(case, response, pages):
    status, error = response.get("status"), response.get("error")
    answer, citations = response.get("answer") or "", response.get("citations") or []
    presented = status in PRESENTED and not error
    expected = case["expected"]
    answerable = expected != "insufficient_evidence"
    facts = [has_fact(fact, answer) for fact in case["facts"]]
    # A value that belongs to another company, contract or edition, in a question about only one.
    wrong = presented and expected not in ("conflict", "clarify") and any(has_fact(f, answer) for f in case["wrong"])
    if answerable:
        correct = presented and all(facts) and not wrong
        if expected == "answered" and status in ("conflicting_evidence", "needs_clarification"):
            correct = False  # Calling a replaced value a conflict, or asking what was already said, is a mistake.
    else:
        correct = not presented and not error
    quotes = [(c["document"], c["page"], fold(c["quote"])) for c in citations]
    supported = [any(d == e["document"] and p == e["page"] and (q in fold(e["quote"]) or fold(e["quote"]) in q)
                     for d, p, q in quotes) for e in case["evidence"]]
    return {
        "id": case["id"], "category": case["category"], "language": case["question_language"], "expected": expected,
        "status": status, "error": error, "latency_ms": response.get("latency_ms"), "correct": correct,
        "presented": presented, "facts_found": sum(facts), "facts_total": len(facts),
        "unsupported_answer": not correct if presented else None,
        "wrong_entity": wrong if expected not in ("conflict", "clarify") else None,
        "extractive_correct": correct if status == "extractive_fallback" and not error else None,
        "citation_support": all(supported) if presented and answerable else None,
        "quotes_verbatim": all(q in fold(pages[d, p]) for d, p, q in quotes) if presented and quotes else None,
        "correct_abstention": correct if not answerable else None,
        "false_abstention": not presented if answerable else None,
        "conflict_detected": presented and all(facts) if expected == "conflict" else None,
        "conflict_labelled": status == "conflicting_evidence" if expected == "conflict" else None,
        "clarified": status == "needs_clarification" if expected == "clarify" else None,
    }


MEASURES = {
    "correct": "Right overall: correct answer, or declined when it should",
    "presented": "Showed an answer",
    "unsupported_answer": "Of the answers shown: wrong, incomplete or not in the evidence",
    "wrong_entity": "Gave a value of another company, contract or edition",
    "extractive_correct": "Extractive answers that were right",
    "citation_support": "Every expected sentence is quoted",
    "quotes_verbatim": "Quotes match the source text",
    "correct_abstention": "No answer in the files: declined",
    "false_abstention": "Answer in the files: declined anyway",
    "conflict_detected": "Conflict: both versions given",
    "conflict_labelled": "Conflict: labelled as one",
    "clarified": "Ambiguous question: asked which one",
}


def rates(rows):
    result = {}
    for name in MEASURES:
        values = [bool(row[name]) for row in rows if row[name] is not None]
        result[name] = {"count": sum(values), "n": len(values)}
    return result


def summarize(rows):
    latencies = [row["latency_ms"] for row in rows if row["latency_ms"] is not None]
    answerable = [row for row in rows if row["expected"] != "insufficient_evidence"]
    return {
        "cases": len(rows), "errors": sum(bool(row["error"]) for row in rows), "overall": rates(rows),
        "coverage": {"count": sum(row["presented"] for row in answerable), "n": len(answerable)},
        "answerable_correct": {"count": sum(row["correct"] for row in answerable), "n": len(answerable)},
        "by_category": {key: rates([r for r in rows if r["category"] == key]) for key in dict.fromkeys(r["category"] for r in rows)},
        "by_language": {key: rates([r for r in rows if r["language"] == key]) for key in ("en", "fr")},
        "latency_ms": {"n": len(latencies), "p50": percentile(latencies, 0.5), "p95": percentile(latencies, 0.95)},
    }
