"""Strict loading and validation for datasets and ranked-page runs.

Validation collects every problem it can find before failing, so a developer
can fix a run in one pass. See ``eval/FORMAT.md`` for the contract.
"""
from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from pathlib import Path

DEV_SPLIT = "dev"
SCOPES = ("selected", "corpus")
MAX_LISTED = 8


class ValidationError(ValueError):
    """Input does not satisfy the documented contract. ``errors`` lists each problem."""

    def __init__(self, subject: str, errors: list[str]):
        self.errors = errors
        shown = errors[:25]
        more = f"\n  ... and {len(errors) - len(shown)} more" if len(errors) > len(shown) else ""
        super().__init__(f"{subject}:\n  - " + "\n  - ".join(shown) + more)


def _unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON key: {key!r}")
        result[key] = value
    return result


def _reject_constant(name):
    raise ValueError(f"Non-standard JSON number {name} is not allowed")


def parse_json(raw: bytes | str, source: str = "input"):
    """Parse JSON rejecting duplicate keys, NaN and Infinity."""
    try:
        return json.loads(raw, object_pairs_hook=_unique_keys, parse_constant=_reject_constant)
    except UnicodeDecodeError as exc:
        raise ValueError(f"{source} is not UTF-8: {exc}") from None
    except json.JSONDecodeError as exc:
        raise ValueError(f"{source} is not valid JSON: {exc}") from None
    except ValueError as exc:
        raise ValueError(f"{source}: {exc}") from None


def read_json(path: str | Path):
    path = Path(path)
    return parse_json(path.read_bytes(), str(path))


def sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _listing(values) -> str:
    values = sorted(values)
    shown = ", ".join(repr(v) for v in values[:MAX_LISTED])
    return shown + (f" and {len(values) - MAX_LISTED} more" if len(values) > MAX_LISTED else "")


def _is_text(value) -> bool:
    return isinstance(value, str) and value.strip() != ""


def _is_page(value) -> bool:
    return type(value) is int and value >= 1


def normalize_space(text: str) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", text)).strip()


class Dataset:
    """A validated dataset. Keeps the exact bytes so runs can be bound to them."""

    def __init__(self, raw: bytes, data: dict, warnings: list[str]):
        self.raw = raw
        self.sha256 = sha256(raw)
        self.data = data
        self.warnings = warnings
        self.documents = {doc["id"]: doc for doc in data["documents"]}
        self.pages = {(doc["id"], page["page"]): page for doc in data["documents"] for page in doc["pages"]}
        self.cases = {case["id"]: case for case in data["cases"]}

    @property
    def version(self):
        return self.data.get("version")

    @property
    def license(self):
        return self.data.get("license")

    def splits(self) -> list[str]:
        return sorted({case["split"] for case in self.data["cases"]})

    def split_cases(self, split: str) -> list[dict]:
        cases = [case for case in self.data["cases"] if case["split"] == split]
        if not cases:
            raise ValidationError("Unknown split", [f"split {split!r} has no cases; available: {_listing(self.splits())}"])
        return cases

    def gold(self, case: dict) -> set:
        return {(ref["document_id"], ref["page"]) for ref in case["supporting_evidence"]}

    def public_view(self, split: str) -> dict:
        """Only what a retriever may see: documents of the split and each question.

        Gold evidence, expected answers, categories and label notes are removed.
        """
        cases = self.split_cases(split)
        doc_ids = [doc["id"] for doc in self.data["documents"] if doc.get("split") == split]
        return {
            "dataset_sha256": self.sha256,
            "split": split,
            "documents": [{"id": d, "title": self.documents[d].get("title", d),
                           "pages": [{"page": p["page"], "text": p["text"]} for p in self.documents[d]["pages"]]}
                          for d in doc_ids],
            "queries": [{"id": c["id"], "question": c["question"], "document_ids": list(c["document_ids"])}
                        for c in cases],
        }


def load_dataset(path: str | Path) -> Dataset:
    raw = Path(path).read_bytes()
    return parse_dataset(raw, str(path))


def parse_dataset(raw: bytes, source: str = "dataset") -> Dataset:
    data = parse_json(raw, source)
    errors, warnings = check_dataset(data)
    if errors:
        raise ValidationError(f"{source} is not a valid dataset", errors)
    return Dataset(raw, data, warnings)


def check_dataset(data) -> tuple[list[str], list[str]]:
    """Return (errors, warnings) for a parsed dataset object."""
    errors: list[str] = []
    warnings: list[str] = []
    if not isinstance(data, dict):
        return ["top level must be a JSON object"], warnings
    documents, cases = data.get("documents"), data.get("cases")
    if not isinstance(documents, list) or not documents:
        errors.append("'documents' must be a non-empty list")
        documents = []
    if not isinstance(cases, list) or not cases:
        errors.append("'cases' must be a non-empty list")
        cases = []

    docs: dict[str, dict] = {}
    page_texts: dict[tuple, str] = {}
    for i, doc in enumerate(documents):
        where = f"documents[{i}]"
        if not isinstance(doc, dict):
            errors.append(f"{where} must be an object")
            continue
        doc_id = doc.get("id")
        if not _is_text(doc_id):
            errors.append(f"{where}.id must be a non-empty string")
            continue
        where = f"document {doc_id!r}"
        if doc_id in docs:
            errors.append(f"{where} is defined more than once")
            continue
        docs[doc_id] = doc
        if not _is_text(doc.get("split")):
            errors.append(f"{where}.split must be a non-empty string")
        pages = doc.get("pages")
        if not isinstance(pages, list) or not pages:
            errors.append(f"{where}.pages must be a non-empty list")
            continue
        for j, page in enumerate(pages):
            if not isinstance(page, dict) or not _is_page(page.get("page")) or not isinstance(page.get("text"), str):
                errors.append(f"{where}.pages[{j}] needs a positive integer 'page' and string 'text'")
                continue
            key = (doc_id, page["page"])
            if key in page_texts:
                errors.append(f"{where} repeats page {page['page']}")
            page_texts[key] = page["text"]

    seen_cases: set = set()
    questions: dict[str, tuple] = {}
    for i, case in enumerate(cases):
        where = f"cases[{i}]"
        if not isinstance(case, dict):
            errors.append(f"{where} must be an object")
            continue
        case_id = case.get("id")
        if not _is_text(case_id):
            errors.append(f"{where}.id must be a non-empty string")
            continue
        where = f"case {case_id!r}"
        if case_id in seen_cases:
            errors.append(f"{where} is defined more than once")
        seen_cases.add(case_id)
        split = case.get("split")
        if not _is_text(split):
            errors.append(f"{where}.split must be a non-empty string")
        if not _is_text(case.get("question")):
            errors.append(f"{where}.question must be a non-empty string")
        else:
            norm = normalize_space(case["question"]).casefold()
            if norm in questions and questions[norm][1] != split:
                warnings.append(f"{where} repeats the question of {questions[norm][0]!r} in split "
                                f"{questions[norm][1]!r} (possible leakage)")
            questions.setdefault(norm, (case_id, split))
        selected = case.get("document_ids")
        if (not isinstance(selected, list) or not selected or not all(_is_text(d) for d in selected)
                or len(set(selected)) != len(selected)):
            errors.append(f"{where}.document_ids must be a non-empty list of distinct document IDs")
            selected = []
        for doc_id in selected:
            if doc_id not in docs:
                errors.append(f"{where} selects unknown document {doc_id!r}")
            elif docs[doc_id].get("split") != split:
                errors.append(f"{where} (split {split!r}) selects document {doc_id!r} from split "
                              f"{docs[doc_id].get('split')!r}; splits must not share documents")
        evidence = case.get("supporting_evidence")
        if not isinstance(evidence, list):
            errors.append(f"{where}.supporting_evidence must be a list (empty when no page supports an answer)")
            continue
        refs = set()
        for j, ref in enumerate(evidence):
            if not isinstance(ref, dict) or not _is_text(ref.get("document_id")) or not _is_page(ref.get("page")):
                errors.append(f"{where}.supporting_evidence[{j}] needs a string 'document_id' and positive integer 'page'")
                continue
            key = (ref["document_id"], ref["page"])
            if key in refs:
                errors.append(f"{where} lists evidence {key[0]} p{key[1]} more than once")
            refs.add(key)
            if ref["document_id"] not in selected:
                errors.append(f"{where} cites {key[0]!r}, which is not in its document_ids")
            elif key not in page_texts:
                errors.append(f"{where} cites missing page {key[0]} p{key[1]}")
            elif "quote" in ref:
                if not _is_text(ref["quote"]):
                    errors.append(f"{where} evidence {key[0]} p{key[1]} has an empty quote")
                elif normalize_space(ref["quote"]) not in normalize_space(page_texts[key]):
                    errors.append(f"{where} quote for {key[0]} p{key[1]} does not occur on that page")

    texts_by_split: dict[str, dict] = {}
    for (doc_id, page), text in page_texts.items():
        norm = normalize_space(text).casefold()
        if len(norm) < 40:
            continue
        split = docs[doc_id].get("split")
        for other_split, seen in texts_by_split.items():
            if other_split != split and norm in seen:
                warnings.append(f"{doc_id} p{page} duplicates {seen[norm]} from split {other_split!r} (possible leakage)")
        texts_by_split.setdefault(split, {}).setdefault(norm, f"{doc_id} p{page}")
    return errors, warnings


def parse_run(raw: bytes, source: str = "run"):
    run = parse_json(raw, source)
    if not isinstance(run, dict):
        raise ValidationError(f"{source} is not a valid run", ["top level must be a JSON object"])
    return run


def load_run(path: str | Path):
    path = Path(path)
    return parse_run(path.read_bytes(), str(path))


def check_run(dataset: Dataset, run, split: str, scope: str = "selected") -> tuple[dict, dict, list[str]]:
    """Validate a run against one split.

    ``scope="selected"`` allows only pages of each case's ``document_ids``;
    ``scope="corpus"`` allows any page of any document in the split.

    Returns ``(rankings, scores, warnings)``. ``rankings`` maps case ID to an
    ordered list of ``(document_id, page)``; ``scores`` maps case ID to the
    list of optional numeric scores when every entry carries one.
    """
    errors: list[str] = []
    warnings: list[str] = []
    if not isinstance(run, dict):
        raise ValidationError("Run is not valid", ["top level must be a JSON object"])
    if scope not in SCOPES:
        raise ValidationError("Invalid scope", [f"scope must be one of {', '.join(SCOPES)}, got {scope!r}"])
    unknown = set(run) - {"dataset_sha256", "rankings", "run_metadata", "split", "scope"}
    if unknown:
        warnings.append(f"ignored top-level fields: {_listing(unknown)}")
    if run.get("dataset_sha256") != dataset.sha256:
        errors.append(f"dataset_sha256 is {run.get('dataset_sha256')!r} but the dataset bytes hash to "
                      f"{dataset.sha256!r}; rankings must come from this exact dataset file")
    if "run_metadata" in run and not isinstance(run["run_metadata"], dict):
        errors.append("run_metadata must be an object when present")
    if "split" in run and run["split"] != split:
        errors.append(f"run declares split {run['split']!r} but split {split!r} is being scored")
    if "scope" in run and run["scope"] != scope:
        errors.append(f"run declares scope {run['scope']!r} but scope {scope!r} is being scored")
    rankings = run.get("rankings")
    if not isinstance(rankings, dict):
        errors.append("rankings must be an object mapping case IDs to ordered lists")
        raise ValidationError("Run is not valid", errors)

    expected = {case["id"]: case for case in dataset.split_cases(split)}
    split_docs = {doc_id for doc_id, doc in dataset.documents.items() if doc.get("split") == split}
    missing = set(expected) - set(rankings)
    extra = set(rankings) - set(expected)
    if missing:
        errors.append(f"missing rankings for {len(missing)} {split!r} case(s): {_listing(missing)} "
                      "(use [] for a query with no results)")
    other = {key for key in extra if key in dataset.cases}
    if other:
        splits = sorted({dataset.cases[key]["split"] for key in other})
        errors.append(f"rankings include {len(other)} case(s) from other split(s) {splits}: {_listing(other)}; "
                      "submit one run per split")
    if extra - other:
        errors.append(f"rankings include unknown case IDs: {_listing(extra - other)}")

    parsed: dict[str, list] = {}
    scores: dict[str, list] = {}
    for key, case in expected.items():
        entries = rankings.get(key)
        if entries is None:
            continue
        if not isinstance(entries, list):
            errors.append(f"rankings[{key!r}] must be a list, got {type(entries).__name__}")
            continue
        ranked = []
        case_scores = []
        for position, ref in enumerate(entries):
            where = f"rankings[{key!r}][{position}]"
            if not isinstance(ref, dict):
                errors.append(f"{where} must be an object with document_id and page")
                continue
            doc_id, page = ref.get("document_id"), ref.get("page")
            if not isinstance(doc_id, str):
                errors.append(f"{where}.document_id must be a string, got {doc_id!r}")
                continue
            if not _is_page(page):
                errors.append(f"{where}.page must be a one-based integer, got {page!r}")
                continue
            if scope == "selected" and doc_id not in case["document_ids"]:
                errors.append(f"{where} returns document {doc_id!r}, which this query did not select "
                              "(score with --scope corpus for open search)")
                continue
            if scope == "corpus" and doc_id not in split_docs:
                errors.append(f"{where} returns document {doc_id!r}, which is not in split {split!r}")
                continue
            if (doc_id, page) not in dataset.pages:
                errors.append(f"{where} returns {doc_id} p{page}, which does not exist")
                continue
            ranked.append((doc_id, page))
            score = ref.get("score")
            if score is not None and (isinstance(score, bool) or not isinstance(score, (int, float))):
                errors.append(f"{where}.score must be a number when present")
            case_scores.append(score)
        parsed[key] = ranked
        if ranked and all(s is not None for s in case_scores):
            scores[key] = case_scores
            if any(a < b for a, b in zip(case_scores, case_scores[1:])):
                warnings.append(f"{key}: scores are not in descending order; list order is used as the ranking")
        elif any(s is not None for s in case_scores):
            warnings.append(f"{key}: only some entries carry a score; tie analysis skipped")
    if errors:
        raise ValidationError("Run does not match the dataset", errors)
    return parsed, scores, warnings


def make_run(dataset: Dataset, rankings: dict, metadata: dict | None = None, split: str | None = None,
             scope: str | None = None) -> dict:
    """Build a run object from ``{case_id: [(document_id, page) or {...}, ...]}``."""
    out = {}
    for key, refs in rankings.items():
        items = []
        for ref in refs:
            if isinstance(ref, dict):
                items.append(dict(ref))
            else:
                doc_id, page = ref[0], ref[1]
                item = {"document_id": doc_id, "page": page}
                if len(ref) > 2:
                    item["score"] = ref[2]
                items.append(item)
        out[key] = items
    run = {"dataset_sha256": dataset.sha256}
    if split is not None:
        run["split"] = split
    if scope is not None:
        run["scope"] = scope
    if metadata:
        run["run_metadata"] = metadata
    run["rankings"] = out
    return run
