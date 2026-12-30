"""French and English keyword ranking for private mode, computed inside PostgreSQL.

BM25 over the chunks the user may question. Each word is stemmed with both the English and the
French dictionary and counted once, so neither language has to be detected. The question and the
passages go through the same `normalized` expression, so there is one definition of a word.
"""
from uuid import UUID

from sqlalchemy import Float, Text, cast, func, literal, literal_column, select, union, union_all, values
from sqlalchemy import column as sql_column

from app.models.models import Document, DocumentChunk

K1, B = 1.2, 0.75  # Textbook values, as in the frozen eval/retrievers baseline. Not tuned.

# Applied in order to lower-case text without accents.
_REWRITES = (
    ("\u00ad", ""),
    (r"(?<=[a-z])[-\u2010][ \t]*\n[ \t]*(?=[a-z])", ""),                           # word split at a line end
    ("œ", "oe"), ("æ", "ae"),
    (r"\m(l|d|j|m|n|s|t|c|qu|jusqu|lorsqu|puisqu)['’]", " "),                       # l'avenant, d'un, qu'il
    (r"(?<![\d.])(\d{1,2})\.(\d{1,2})\.(\d{4})(?![\d.])", r"\1 \2 \3"),              # 12.03.2026
    (r"(?<=\d)(?<!\d{4})[,.'’](?=\d{3}(?!\d))", ""),                                # 1,200 and 1.200
    # A space may separate thousands or table columns, so keep the parts and add the joined number.
    (r"(?<![\d.])(\d{1,3}) (\d{3}) (\d{3})(?!\d)", r"\1 \2 \3 \1\2\3"),
    (r"(?<![\d.])(\d{1,3}) (\d{3})(?!\d)", r"\1 \2 \1\2"),
    (r"(?<=\d),(?=\d{1,2}(?!\d))", "."),                                            # 4,5 and 4.5
    (r"(?<=\d)\.00(?![\d.])", ""),                                                  # 1200.00
    (r"(?<![\d.])0(\d)(?![\d.])", r"\1"),                                           # 05 in a date
    (r"[^[:alnum:].]+", " "),
    (r"\.(?!\d)|(?<!\d)\.", " "),
)
_MONTHS = (
    ("january", "janvier"), ("february", "fevrier"), ("march", "mars"), ("april", "avril"), ("may", "mai"),
    ("june", "juin"), ("july", "juillet"), ("august", "aout"), ("september", "septembre"),
    ("october", "octobre"), ("november", "novembre"), ("december", "decembre"),
)
_LANGUAGES = ("english", "french")


def normalized(expression):
    result = func.lower(func.regexp_replace(
        func.normalize(expression, literal_column("NFKD")), "[\u0300-\u036f]", "", "g"))
    for pattern, replacement in _REWRITES:
        result = func.regexp_replace(result, pattern, replacement, "g")
    return result


def _vector(language: str, expression):
    return func.to_tsvector(literal_column(f"'{language}'::regconfig"), expression)


def _question_terms(question: str):
    """(language, word number, lexeme). A month in one language also matches its name in the other."""
    split = func.regexp_split_to_table(normalized(literal(question, Text)), " +").table_valued(
        "word", with_ordinality="position", name="split").render_derived()
    words = select(func.min(split.c.position).label("term"), split.c.word).where(split.c.word != "").group_by(
        split.c.word).cte("words")
    pairs = values(sql_column("name", Text), sql_column("other", Text), name="months").data(
        [*_MONTHS, *((french, english) for english, french in _MONTHS)])
    alternatives = union(
        select(words.c.term, words.c.word),
        select(words.c.term, pairs.c.other).join_from(words, pairs, pairs.c.name == words.c.word),
    ).cte("alternatives")
    parts = []
    for language in _LANGUAGES:
        lexeme = func.unnest(_vector(language, alternatives.c.word)).table_valued(
            "lexeme", "positions", "weights", name=f"{language}_terms").render_derived()
        parts.append(select(literal_column(f"'{language}'", Text).label("language"), alternatives.c.term,
                            lexeme.c.lexeme).select_from(alternatives.join(lexeme, literal(True))))
    return union(*parts).cte("terms")


def bm25(question: str, document_ids: list[UUID], accessible, limit: int):
    """Select (id, score, coverage) for the best chunks; coverage is the share of question words found.

    `accessible` selects the documents the user may question. It restricts the first step, so other
    documents influence neither the candidates nor the word frequencies.
    """
    passages = (
        select(DocumentChunk.id, DocumentChunk.document_id, DocumentChunk.chunk_index,
               func.greatest(DocumentChunk.token_count, 1).label("length"),
               normalized(DocumentChunk.content).label("words"))
        .join(Document, DocumentChunk.document_id == Document.id)
        .where(Document.id.in_(document_ids), Document.id.in_(accessible))
        .cte("passages")
    )
    terms = _question_terms(question)
    found = []
    for language in _LANGUAGES:
        lexeme = func.unnest(_vector(language, passages.c.words)).table_valued(
            "lexeme", "positions", "weights", name=f"{language}_words").render_derived()
        found.append(
            select(passages.c.id, terms.c.term, func.sum(func.cardinality(lexeme.c.positions)).label("count"))
            .select_from(passages.join(lexeme, literal(True)).join(
                terms, (terms.c.lexeme == lexeme.c.lexeme) & (terms.c.language == language)))
            .group_by(passages.c.id, terms.c.term))
    either = union_all(*found).subquery()
    matches = select(either.c.id, either.c.term, cast(func.max(either.c.count), Float).label("count")).group_by(
        either.c.id, either.c.term).cte("matches")
    spread = select(matches.c.term, func.count().label("passages")).group_by(matches.c.term).cte("spread")
    corpus = select(func.count().label("size"), cast(func.avg(passages.c.length), Float).label("length")).select_from(
        passages).cte("corpus")
    words = select(func.count(func.distinct(terms.c.term))).scalar_subquery()
    weight = func.ln(1 + (corpus.c.size - spread.c.passages + 0.5) / (spread.c.passages + 0.5))
    damping = K1 * (1 - B + B * passages.c.length / corpus.c.length)
    score = func.sum(weight * matches.c.count * (K1 + 1) / (matches.c.count + damping)).label("score")
    return (
        select(passages.c.id, score, (cast(func.count(), Float) / words).label("coverage"))
        .select_from(matches.join(spread, spread.c.term == matches.c.term)
                     .join(passages, passages.c.id == matches.c.id).join(corpus, literal(True)))
        .group_by(passages.c.id, passages.c.document_id, passages.c.chunk_index)
        .order_by(score.desc(), passages.c.document_id, passages.c.chunk_index)
        .limit(limit)
    )
