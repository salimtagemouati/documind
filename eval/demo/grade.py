"""Grade the public demo's quotes. Quotes are verbatim, so no judgement is needed: labels are text in the files."""
import re

CITATION = re.compile(r"\s*\[Source (\d+)(?:, Page (\d+))?\]")
ABSTENTION = "This information is not found in the provided document evidence."


def flat(text):
    return re.sub(r"\s+", " ", text).strip()


def quotes_of(answer):
    """(quote, source number, page or None) for every quoted passage of an answer."""
    found, start = [], 0
    for match in CITATION.finditer(answer):
        found.append((flat(answer[start:match.start()]), int(match[1]), int(match[2]) if match[2] else None))
        start = match.end()
    return found


def grade(case, response, documents):
    quotes = quotes_of(response["answer"])
    sources = response["sources"]
    shown = bool(quotes)
    met = [any(one in quote for one in group for quote, _, _ in quotes) for group in case["required"]]
    relevant = [*(one for group in case["required"] for one in group), *case["also"]]
    cited = all(0 < number <= len(sources) and quote in flat(sources[number - 1]["content"])
                and page == sources[number - 1]["page"]
                and quote in flat("\n".join(documents[sources[number - 1]["document"]]["pages"][(page or 1) - 1:page]))
                for quote, number, page in quotes)
    wrong = case["wrong"]
    other = shown and bool(wrong) and any(
        sources[number - 1]["document"] == wrong[4:] if wrong.startswith("doc:") else wrong in quote
        for quote, number, _ in quotes)
    if case["expect"] == "answer":
        correct, unsupported = shown and all(met) and not other, shown and not any(met)
    elif case["expect"] == "either":
        correct = not shown or sum(met) >= min(2, len(met))
        unsupported = shown and not any(met)
    else:
        correct, unsupported = not shown, shown
    return {"id": case["id"], "category": case["category"], "expect": case["expect"], "correct": correct, "shown": shown,
            "unsupported": unsupported, "wrong_entity": other, "citations_valid": cited if shown else None,
            "incomplete": case["expect"] == "answer" and any(met) and not all(met),
            "closest_offered": not shown and bool(response.get("closest")),
            "closest_right": not shown and all(any(one in flat(quote) for one in group for quote in response.get("closest", []))
                                               for group in case["required"]) and case["expect"] == "answer",
            "extra": shown and any(not any(one in quote for one in relevant) for quote, _, _ in quotes)}


def summary(grades, latencies):
    def share(items, key):
        items = list(items)
        return [sum(bool(item[key]) for item in items), len(items)]
    answerable = [item for item in grades if item["expect"] == "answer"]
    unanswerable = [item for item in grades if item["expect"] == "decline"]
    shown = [item for item in grades if item["shown"]]
    ordered = sorted(latencies)
    return {
        "right_overall": share(grades, "correct"),
        "answerable_answered": share(answerable, "shown"),
        "answerable_correct": share(answerable, "correct"),
        "false_abstention": [sum(not item["shown"] for item in answerable), len(answerable)],
        "closest_passage_right": share((item for item in answerable if item["closest_offered"]), "closest_right"),
        "closest_offered_without_answer": share(unanswerable, "closest_offered"),
        "incomplete": share(answerable, "incomplete"),
        "unanswerable_declined": share(unanswerable, "correct"),
        "unsupported": share(grades, "unsupported"),
        "unsupported_unrelated": share((item for item in grades if item["category"] in ("unrelated", "overlap")), "unsupported"),
        "wrong_entity": share(grades, "wrong_entity"),
        "answers_with_unrelated_extra": share(shown, "extra"),
        "citations_valid": share(shown, "citations_valid"),
        "latency_ms": {"p50": ordered[len(ordered) // 2], "p95": ordered[int(len(ordered) * 0.95)]} if ordered else None,
    }
