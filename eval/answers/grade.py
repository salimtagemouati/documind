"""Deterministic grading of cited answers. Standard library only; no model, no provider.

It grades typed facts (amounts, dates, numbers with units, strings) and the mechanics of
citations. It cannot judge prose: a correct number inside a misleading sentence still passes,
which is why RUBRIC.md defines a human review.
"""
import math
import re
import unicodedata

MONTH_NAMES = {name: i for i, names in enumerate((
    ("january", "janvier"), ("february", "fevrier"), ("march", "mars"), ("april", "avril"), ("may", "mai"),
    ("june", "juin"), ("july", "juillet"), ("august", "aout"), ("september", "septembre"),
    ("october", "octobre"), ("november", "novembre"), ("december", "decembre")), 1) for name in names}
NUMBER_WORDS = {word: value for value, words in {
    1: "one un une", 2: "two deux", 3: "three trois", 4: "four quatre", 5: "five cinq", 6: "six", 7: "seven sept",
    8: "eight huit", 9: "nine neuf", 10: "ten dix", 12: "twelve douze", 14: "fourteen quatorze",
    15: "fifteen quinze", 16: "sixteen seize", 24: "twenty-four vingt-quatre", 30: "thirty trente",
    60: "sixty soixante"}.items() for word in words.split()}
CURRENCY = {"EUR": ("eur", "€", "euro"), "GBP": ("gbp", "£", "pound", "livre")}
NUMBER = re.compile(r"(?<![\w.,-])\d{1,3}(?:[ .,]\d{3})+(?:[.,]\d{1,2})?(?![\w])|(?<![\w.,-])\d+(?:[.,]\d+)?")


def fold(value):
    """Compare text without case, accents, typographic quotes or spacing differences."""
    value = unicodedata.normalize("NFKD", value).replace("’", "'").replace("‑", "-").replace("–", "-")
    value = "".join(char for char in value if not unicodedata.combining(char))
    return " ".join(value.casefold().split())


def parse_number(token):
    token = token.replace(" ", "")
    decimal = re.search(r"[.,](\d{1,2})$", token)
    if decimal and not re.fullmatch(r"\d{1,3}(?:[.,]\d{3})+", token):
        return float(re.sub(r"[.,]", "", token[:decimal.start()]) + "." + decimal.group(1))
    return float(re.sub(r"[.,]", "", token))


def numbers(folded):
    for match in NUMBER.finditer(folded):
        yield parse_number(match.group()), match.start(), match.end()
    for match in re.finditer(r"[a-z]+(?:-[a-z]+)*", folded):
        if match.group() in NUMBER_WORDS:
            yield float(NUMBER_WORDS[match.group()]), match.start(), match.end()


def dates(folded):
    found = {match.group() for match in re.finditer(r"\b\d{4}-\d{2}-\d{2}\b", folded)}
    names = "|".join(MONTH_NAMES)
    for day, month, year in re.findall(rf"\b(\d{{1,2}})(?:st|nd|rd|th|er)?(?: of)? ({names}),? (\d{{4}})\b", folded):
        found.add(f"{year}-{MONTH_NAMES[month]:02}-{int(day):02}")
    for month, day, year in re.findall(rf"\b({names}) (\d{{1,2}})(?:st|nd|rd|th)?,? (\d{{4}})\b", folded):
        found.add(f"{year}-{MONTH_NAMES[month]:02}-{int(day):02}")
    for day, month, year in re.findall(r"\b(\d{1,2})[/.](\d{1,2})[/.](\d{4})\b", folded):
        found.add(f"{year}-{int(month):02}-{int(day):02}")
    return found


def has_fact(fact, value):
    folded = fold(value)
    if fact["type"] == "text":
        return any(re.search(rf"(?<!\w){re.escape(fold(item))}(?!\w)", folded) for item in fact["any_of"])
    if fact["type"] == "date":
        return fact["value"] in dates(folded)
    if fact["type"] == "amount":
        marks = CURRENCY[fact["currency"]]
        return any(math.isclose(number, fact["value"], abs_tol=0.005)
                   and any(mark in folded[max(0, start - 8):start] + folded[end:end + 12] for mark in marks)
                   for number, start, end in numbers(folded))
    units = [fold(unit) for unit in fact["units"]]
    return any(math.isclose(number, fact["value"], abs_tol=0.005)
               and (not units or re.match(rf"[ -]?(?:[a-z']+ ){{0,2}}(?:{'|'.join(map(re.escape, units))})", folded[end:]))
               for number, _, end in numbers(folded))


def grade(case, response, pages):
    """Grade one response: {"status", "answer", "citations": [{"document","page","quote"}], "error"?}.

    `pages` maps (document, page) to source text. Fields that do not apply are None, so that they
    are left out of a rate instead of counting as a pass or a failure.
    """
    answered = response.get("status") in ("answered", "extractive_fallback") and not response.get("error")
    citations = response.get("citations") or []
    answer = response.get("answer") or ""
    expected_answer = case["expected"] != "insufficient_evidence"
    known = [c for c in citations if (c.get("document"), c.get("page")) in pages and c["document"] in case["documents"]]
    quoted = [c for c in known if c.get("quote") and fold(c["quote"]) in fold(pages[c["document"], c["page"]])]
    facts = [has_fact(fact, answer) for fact in case["facts"]]
    quotes = "\n".join(c["quote"] for c in quoted)
    gold = {(e["document"], e["page"]) for e in case["evidence"]}
    cited = {(c["document"], c["page"]) for c in quoted}
    leaked = [item for item in case["forbidden"] if fold(item) in fold(answer + "\n" + quotes)]
    correct = answered and all(facts) and not leaked if expected_answer else None
    return {
        "id": case["id"], "category": case["category"], "language": case["question_language"],
        "expected": case["expected"], "status": response.get("status"), "error": response.get("error"),
        "factually_correct": correct,
        "facts_found": sum(facts) if expected_answer else None, "facts_total": len(facts) if expected_answer else None,
        "citation_ids_valid": len(known) == len(citations) if answered and citations else None,
        "quotes_valid": len(quoted) == len(citations) if answered and citations else None,
        "has_citation": bool(citations) if answered else None,
        "citation_supports_facts": all(has_fact(f, quotes) for f in case["facts"]) if answered and expected_answer else None,
        "evidence_covered": len(gold & cited) / len(gold) if answered and gold else None,
        "correct_abstention": not answered and not response.get("error") if not expected_answer else None,
        "false_abstention": not answered if expected_answer else None,
        "conflict_reported": correct if case["expected"] == "conflict" else None,
        "forbidden_text": bool(leaked) if case["forbidden"] else None,
        "denied_document_cited": any(c.get("document") in case["denied_documents"] for c in citations)
        if case["denied_documents"] else None,
        "latency_ms": response.get("latency_ms"), "first_token_ms": response.get("first_token_ms"),
    }


RATES = ("factually_correct", "citation_ids_valid", "quotes_valid", "has_citation", "citation_supports_facts",
         "evidence_covered", "correct_abstention", "false_abstention", "conflict_reported", "forbidden_text",
         "denied_document_cited")


def percentile(values, share):
    """Nearest-rank percentile, so every reported latency is one that was measured."""
    ordered = sorted(values)
    return ordered[max(0, math.ceil(share * len(ordered)) - 1)] if ordered else None


def summarize(rows):
    """Separate rates with their own denominators. There is deliberately no combined score."""
    def rates(subset):
        result = {}
        for name in RATES:
            values = [float(row[name]) for row in subset if row[name] is not None]
            result[name] = {"rate": round(sum(values) / len(values), 4) if values else None, "n": len(values)}
        return result

    latencies = [row["latency_ms"] for row in rows if row["latency_ms"] is not None]
    first = [row["first_token_ms"] for row in rows if row["first_token_ms"] is not None]
    return {
        "cases": len(rows), "errors": sum(bool(row["error"]) for row in rows), "overall": rates(rows),
        "by_language": {key: rates([r for r in rows if r["language"] == key]) for key in sorted({r["language"] for r in rows})},
        "by_category": {key: rates([r for r in rows if r["category"] == key]) for key in sorted({r["category"] for r in rows})},
        "latency_ms": {"n": len(latencies), "p50": percentile(latencies, 0.5), "p95": percentile(latencies, 0.95)},
        "first_token_ms": {"n": len(first), "p50": percentile(first, 0.5), "p95": percentile(first, 0.95)},
    }
