"""Convert retrieval results from common frameworks into ordered page references.

These helpers duck-type the result objects and import no framework. The
metadata keys and page bases below are common defaults, not guarantees: they
depend on the loader that created each chunk. Check one result from your own
pipeline before trusting a mapping. Only ``page_refs`` is exercised against
real retrievers in this repository; the framework presets are tested with
stand-in objects that mimic the documented attribute shapes.
"""
from __future__ import annotations

from typing import Callable, Iterable, Mapping


class AdapterError(ValueError):
    pass


def _page_number(value, base: int, where: str) -> int:
    if isinstance(value, str) and value.strip().isdigit():
        value = int(value.strip())
    if type(value) is not int:
        raise AdapterError(f"{where}: page {value!r} is not an integer; map page labels (e.g. roman numerals) "
                           "to physical pages before scoring")
    page = value - base + 1
    if page < 1:
        raise AdapterError(f"{where}: page {value!r} with base {base} is below 1")
    return page


def page_refs(items: Iterable, document_id: Callable, page: Callable, *, page_base: int = 1,
              score: Callable | None = None, id_map: Mapping | None = None) -> list[dict]:
    """Map ranked items to ``{"document_id", "page"[, "score"]}`` preserving order and duplicates.

    ``page_base`` is the number the source uses for the first page (0 or 1).
    ``id_map`` translates source identifiers such as file paths to dataset IDs.
    """
    refs = []
    for position, item in enumerate(items):
        where = f"result {position}"
        source_id = document_id(item)
        doc_id = id_map.get(source_id, source_id) if id_map is not None else source_id
        if not isinstance(doc_id, str):
            raise AdapterError(f"{where}: document identifier {source_id!r} did not map to a string")
        ref = {"document_id": doc_id, "page": _page_number(page(item), page_base, where)}
        if score is not None and score(item) is not None:
            ref["score"] = float(score(item))
        refs.append(ref)
    return refs


def _meta(obj, attr):
    value = getattr(obj, attr, None)
    return value if isinstance(value, Mapping) else {}


def from_langchain(documents: Iterable, *, document_key: str = "source", page_key: str = "page",
                   page_base: int = 0, id_map: Mapping | None = None) -> list[dict]:
    """LangChain ``Document`` objects (``.metadata``). PyPDF-style loaders commonly store a zero-based page."""
    return page_refs(documents, lambda d: _meta(d, "metadata").get(document_key),
                     lambda d: _meta(d, "metadata").get(page_key), page_base=page_base, id_map=id_map)


def from_llamaindex(nodes: Iterable, *, document_key: str = "file_name", page_key: str = "page_label",
                    page_base: int = 1, id_map: Mapping | None = None) -> list[dict]:
    """LlamaIndex ``NodeWithScore`` (``.node.metadata``, ``.score``) or bare nodes."""
    def node(item):
        return getattr(item, "node", item)
    return page_refs(nodes, lambda n: _meta(node(n), "metadata").get(document_key),
                     lambda n: _meta(node(n), "metadata").get(page_key), page_base=page_base,
                     score=lambda n: getattr(n, "score", None), id_map=id_map)


def from_haystack(documents: Iterable, *, document_key: str = "file_path", page_key: str = "page_number",
                  page_base: int = 1, id_map: Mapping | None = None) -> list[dict]:
    """Haystack 2.x ``Document`` objects (``.meta``, ``.score``)."""
    return page_refs(documents, lambda d: _meta(d, "meta").get(document_key),
                     lambda d: _meta(d, "meta").get(page_key), page_base=page_base,
                     score=lambda d: getattr(d, "score", None), id_map=id_map)
