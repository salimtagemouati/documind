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
