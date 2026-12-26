from app.services.local_excerpts import matching_excerpts


def test_sentence_preferred_over_heading_with_same_overlap():
    chunk = {"document_id": "d1", "page_number": 2,
             "content": "Warranty\nThe warranty lasts twelve months from delivery."}
    answer = matching_excerpts("How long is the warranty?", [chunk], "none")
    assert answer == "The warranty lasts twelve months from delivery. [Source 1, Page 2]"


def test_heading_used_when_it_is_the_only_match():
    chunk = {"document_id": "d1", "page_number": None, "content": "Warranty\nPayment is due monthly."}
    assert matching_excerpts("warranty terms", [chunk], "none") == "Warranty [Source 1]"


def test_abstains_without_overlap():
    chunk = {"document_id": "d1", "content": "Payment is due monthly."}
    assert matching_excerpts("warranty", [chunk], "none") == "none"


def test_coverage_question_quotes_both_sentences_once():
    chunk = {"document_id": "d1", "page_number": 2,
             "content": "The warranty lasts two years. It covers labor and parts. Contact the desk for support."}
    answer = matching_excerpts("How long is the warranty and what does it cover?", [chunk, chunk], "none")
    assert answer == ("The warranty lasts two years. [Source 1, Page 2]\n\n"
                      "It covers labor and parts. [Source 1, Page 2]")


def test_multiple_files_retain_page_and_source_numbers():
    chunks = [
        {"document_id": "a", "page_number": 3, "content": "The setup fee is $90."},
        {"document_id": "b", "page_number": 2, "content": "The setup fee is $70."},
        {"document_id": "a", "page_number": 7, "content": "Our warranty lasts twelve months."},
        {"document_id": "c", "page_number": 1, "content": "Terms are governed by local law."},
    ]
    answer = matching_excerpts("What are the setup fees and warranty?", chunks, "none")
    assert answer.splitlines()[::2] == [
        "The setup fee is $90. [Source 1, Page 3]",
        "Our warranty lasts twelve months. [Source 3, Page 7]",
        "The setup fee is $70. [Source 2, Page 2]",
    ]


def test_never_cite_truncated_away_match():
    chunk = {"document_id": "a", "content": "x" * 1300 + " warranty"}
    assert matching_excerpts("warranty", [chunk], "none") == "none"


def test_quote_continues_across_a_wrapped_pdf_line():
    chunk = {"document_id": "d1", "page_number": 3,
             "content": "Coverage\nThe warranty lasts 24 months from the\ninstallation date.\nParts are included."}
    answer = matching_excerpts("How long is the warranty?", [chunk], "none")
    assert answer == "The warranty lasts 24 months from the installation date. [Source 1, Page 3]"
