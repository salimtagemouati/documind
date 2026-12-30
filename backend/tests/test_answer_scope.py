"""Whose document is quoted, whether it answers, and when to say nothing. All examples are invented."""
import json

import pytest

from app.services import grounded, scope
from tests.test_grounded_contract import Scripted, abstain, reply

ORLA = ("Beacon Lifts · Service contract · Page {} of 3", "This contract is made between Beacon Lifts and Orla Clinic.",
        "Beacon Lifts answers a breakdown within 4 hours of the call. The yearly charge is £6,300.",
        "See also section 9 (Breakdown charges).")
PENDLE = ("Beacon Lifts · Service contract · Page {} of 3", "This contract is made between Beacon Lifts and Pendle Library.",
          "Beacon Lifts answers a breakdown within 9 hours of the call. The yearly charge is £2,150.",
          "See also section 9 (Breakdown charges).")


def document(key, parts, name="contract.pdf"):
    header, *pages = parts
    return [{"content": f"{header.format(number)}\n\n{text}", "page_number": number, "document_id": key, "document_name": name}
            for number, text in enumerate(pages, 1)]


def texts(*documents):
    return {pages[0]["document_id"]: "\n".join(page["content"] for page in pages) for pages in documents}


ORLA_PAGES, PENDLE_PAGES = document("orla", ORLA), document("pendle", PENDLE)
BOTH, BOTH_TEXTS = [*ORLA_PAGES, *PENDLE_PAGES], texts(ORLA_PAGES, PENDLE_PAGES)
NOTICE = [{"content": "Beacon Lifts\n\nAMENDMENT\n\nThis amendment replaces a term of the Orla Clinic contract. "
           "The yearly charge is £7,050 from 1 May 2027.", "page_number": 1, "document_id": "notice", "document_name": "scan.pdf"}]
REPORT = [{"content": "Visit report for Orla Clinic.\n\nThe notice in the lobby says that a breakdown is answered within 6 hours "
           "of the call.", "page_number": 1, "document_id": "report", "document_name": "report.pdf"}]


def quoted(question, evidence=BOTH, documents=None):
    return grounded.extract(question, evidence, "test", documents=documents)


# ─── Names ───────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("question,names", [
    ("What does Orla Clinic pay?", ["Orla", "Clinic"]),
    ("Quel est le prix pour la Clinique Bérénice en mars ?", ["Clinique", "Bérénice"]),
    ("Orla's yearly charge?", ["Orla"]),
    ("Is EG-4471 still valid in March?", ["EG-4471"]),
    ("What Is The Yearly Charge For Lifts?", []),  # a title: capitals say nothing
    ("What is the yearly charge?", []),
])
def test_names_in_a_question(question, names):
    assert scope.question_names(question) == names


def test_a_name_on_the_first_page_identifies_every_page_of_the_document():
    found = scope.resolve("What is Pendle's yearly charge?", BOTH_TEXTS)
    assert found.about == {"pendle"} and found.unknown == ()
    assert scope.resolve("What is the yearly charge?", BOTH_TEXTS).about is None
    assert scope.resolve("What is Tarn's yearly charge?", BOTH_TEXTS).unknown == ("Tarn",)
    follow_up = scope.resolve("And the yearly charge?", BOTH_TEXTS, history=[{"question": "Does Orla have a lift?"}])
    assert follow_up.about == {"orla"}
    assert scope.resolve("Quel est le prix de Berenice ?", {"a": "Clinique Bérénice", "b": "Autre"}).about == {"a"}


@pytest.mark.parametrize("first,second,same", [
    ("insured", "insurance", True), ("conservees", "conservation", True), ("notified", "notifies", True),
    ("premium", "premises", False), ("rent", "rental", True), ("clock", "cloak", False),
])
def test_word_forms(first, second, same):
    assert scope.same_word(first, second) is same


# ─── Quoted fallback ─────────────────────────────────────────────────────────
def test_quotes_only_the_document_that_was_asked_about():
    result = quoted("What yearly charge does Pendle Library pay?", documents=BOTH_TEXTS)
    assert result.status == "extractive_fallback" and result.extracted
    assert "£2,150" in result.answer and "£6,300" not in result.answer
    assert [BOTH[citation.source - 1]["document_id"] for citation in result.citations] == ["pendle"]


@pytest.mark.parametrize("question", [
    "What yearly charge does Tarn Museum pay?",  # nobody the documents know
    "Who is the director of Orla Clinic?",  # not stated
    "What are the breakdown charges of Orla Clinic?",  # only a pointer to another section
    "What does page 2 of the Orla contract say?",  # only the running header matches
    "What is Orla's yearly charge and when is it due?",  # one sentence would answer half
    "Quel est le prix annuel pour Orla ?",  # other language: words cannot be compared
])
def test_declines_instead_of_quoting_the_closest_text(question):
    result = quoted(question, documents=BOTH_TEXTS)
    assert (result.status, result.citations) == ("insufficient_evidence", [])


def test_rank_never_decides():
    evidence = [*ORLA_PAGES, *PENDLE_PAGES]
    for order in (evidence, evidence[::-1]):
        assert "£2,150" in quoted("What yearly charge does Pendle pay?", order, BOTH_TEXTS).answer


def test_an_unnamed_document_is_asked_for():
    named = [{**page, "document_name": f"{page['document_id']}.pdf"} for page in BOTH]
    lines = quoted("What is the yearly charge?", named, BOTH_TEXTS).answer.split("\n\n")
    assert lines[1].startswith("orla.pdf: ") and lines[2].startswith("pendle.pdf: ")
    result = quoted("What is the yearly charge?", documents=BOTH_TEXTS)
    assert result.status == "needs_clarification" and result.answer.startswith(grounded.LEADS["needs_clarification"]["en"])
    assert "£6,300" in result.answer and "£2,150" in result.answer and len(result.citations) == 2


def test_two_sources_about_the_same_company_are_a_conflict():
    evidence = [*ORLA_PAGES, *REPORT]
    result = quoted("Within how many hours is a breakdown answered at Orla Clinic?", evidence, texts(ORLA_PAGES, REPORT))
    assert result.status == "conflicting_evidence" and len(result.citations) == 2
    assert "4 hours" in result.answer and "6 hours" in result.answer


def test_a_replaced_value_is_not_quoted_beside_the_new_one():
    evidence = [*ORLA_PAGES, *NOTICE]
    assert quoted("What is the yearly charge of Orla Clinic?", evidence, texts(ORLA_PAGES, NOTICE)).status \
        == "insufficient_evidence"


def test_headers_headings_and_pointers_are_not_sentences():
    found = [sentence for _, _, sentence in scope.sentences(ORLA_PAGES)]
    assert not any("Page" in sentence or "See also" in sentence for sentence in found) and len(found) == 3


GUIDE = [{"content": f"Harbour guide\n\nSection {number}. {topic}: {site}\n\n{text}", "page_number": number,
          "document_id": "guide", "document_name": "guide.pdf"} for number, (topic, site, text) in enumerate([
              ("Fuel point", "Brae", "The fuel point is beside the slipway."),
              ("Fuel point", "Skelwick", "The fuel point is beside the ice house."),
              ("Night berth", "Brae", "A night berth costs £18."), ("Night berth", "Skelwick", "A night berth costs £26."),
              ("Water", "Brae", "Water is free."), ("Water", "Skelwick", "Water is metered."),
          ], 1)]


def test_sections_about_another_site_of_the_same_document():
    question, full = "What does a night berth at Skelwick cost?", texts(GUIDE)
    found = scope.resolve(question, full)
    assert found.counterparts == {"brae"} and found.about is None
    assert "£26" in quoted(question, GUIDE, full).answer
    without = [page for page in GUIDE if "£26" not in page["content"]]
    assert quoted(question, without, full).status == "insufficient_evidence"


def test_the_first_and_last_site_of_a_page_are_counterparts_too():
    topics = ("Beds", "There are {} beds."), ("Supper", "Supper is at {}."), ("Lamp oil", "Lamp oil comes from {}.")
    values = ("nine", "six", "the quay"), ("twelve", "seven", "the mainland"), ("four", "eight", "the farm")
    pages = [{"content": "Hostel guide\n\n" + "\n\n".join(
        f"{topic}: {site}\n\n{text.format(row[column])}" for site, row in zip(("Tornay", "Ulva", "Vaila"), values)),
        "page_number": column + 1, "document_id": "h", "document_name": "h.pdf"} for column, (topic, text) in enumerate(topics)]
    for site, right in (("Tornay", "quay"), ("Ulva", "mainland"), ("Vaila", "farm")):
        question = f"Where does the lamp oil at {site} come from?"
        assert len(scope.resolve(question, texts(pages)).counterparts) == 2
        assert right in quoted(question, pages, texts(pages)).answer


def test_roles_are_not_counterparts():
    text = "The rent is paid by the Tenant. Repairs are done by the Landlord. Keys kept by the Tenant or by the Landlord."
    assert scope.resolve("What must the Tenant pay?", {"a": text * 3}).counterparts == frozenset()


# ─── Written answers ─────────────────────────────────────────────────────────
async def ask(provider, question, evidence=BOTH, documents=BOTH_TEXTS):
    return await grounded.answer_from_evidence(provider, question, evidence, documents=documents)


FOUR = ("E2", "Beacon Lifts answers a breakdown within 4 hours of the call.")
NINE = ("E5", "Beacon Lifts answers a breakdown within 9 hours of the call.")


@pytest.mark.asyncio
async def test_the_same_clause_of_another_company_is_not_a_conflict():
    provider = Scripted(reply("Within 9 hours.", NINE))
    result = await ask(provider, "How fast is a breakdown answered at Pendle Library?")
    assert result.status == "answered" and not result.repaired and not provider.checks


@pytest.mark.asyncio
async def test_a_figure_of_another_company_is_never_shown():
    wrong = reply("Within 4 hours.", FOUR)
    result = await ask(Scripted(wrong, wrong), "How fast is a breakdown answered at Pendle Library?")
    assert result.status == "insufficient_evidence" and "4 hours" not in result.answer
    mixed = reply("Within 9 hours, or 4 hours.", NINE, FOUR)
    result = await ask(Scripted(mixed, mixed), "How fast is a breakdown answered at Pendle Library?")
    assert "4 hours" not in result.answer
    compared = await ask(Scripted(mixed), "Compare the breakdown response of Orla and Pendle.")
    assert compared.status == "answered" and "4 hours" in compared.answer


@pytest.mark.asyncio
async def test_a_written_answer_from_another_section_is_refused():
    wrong = reply("It costs £18.", ("E3", "A night berth costs £18."))
    provider = Scripted(wrong, wrong)
    result = await ask(provider, "What does a night berth at Skelwick cost?", GUIDE[:3], texts(GUIDE))
    assert result.status == "insufficient_evidence" and "£18" not in result.answer
    assert "Brae" in provider.calls[1]["messages"][-1]["content"]


@pytest.mark.asyncio
async def test_a_word_taken_from_another_section_without_citing_it_is_refused():
    pointer = ("E2", "Section 2. Fuel point: Skelwick")
    borrowed = reply("The fuel point at Skelwick is by the slipway.", pointer)
    guide = [GUIDE[0], {**GUIDE[1], "content": "Contents\n\nSection 2. Fuel point: Skelwick"}]
    result = await ask(Scripted(borrowed, borrowed), "Where is the fuel point at Skelwick?", guide, texts(GUIDE))
    assert result.status == "insufficient_evidence" and "slipway" not in result.answer


@pytest.mark.asyncio
@pytest.mark.parametrize("answers,status", [(True, "answered"), (False, "insufficient_evidence")])
async def test_quotes_that_share_no_word_with_the_question_are_checked(answers, status):
    provider = Scripted(reply("Four hours.", FOUR), answers_question=answers)
    result = await ask(provider, "What happens to a forgotten umbrella at Orla Clinic?")
    assert result.status == status and len(provider.checks) == 1


@pytest.mark.parametrize("text,replaced", [
    ("This edition replaces the 2026 edition.", True), ("Le montant est modifié comme suit.", True),
    ("The memo does not say whether it replaces the policy.", False), ("Les titres ne modifient pas le sens.", False),
])
def test_replacement_wording(text, replaced):
    assert scope.says_replaced(text) is replaced


@pytest.mark.asyncio
@pytest.mark.parametrize("same,status", [(True, "answered"), (False, "insufficient_evidence")])
async def test_a_name_no_document_contains_is_checked_before_showing(same, status):
    provider = Scripted(reply("Within 4 hours.", FOUR), same_subject=same)
    result = await ask(provider, "How fast is a breakdown answered at Tarn Museum?", ORLA_PAGES, texts(ORLA_PAGES))
    assert result.status == status and len(provider.checks) == 1
    assert "Tarn" in provider.checks[0][1]["content"]


@pytest.mark.asyncio
async def test_the_fallback_is_checked_too():
    question = "What yearly charge does Pendle Library pay?"
    shown = await ask(Scripted("broken", "broken"), question)
    assert shown.status == "extractive_fallback" and shown.validation == "repair_failed:invalid_json"
    refused = await ask(Scripted("broken", "broken", answers_question=False), question)
    assert refused.status == "insufficient_evidence" and refused.citations == []


@pytest.mark.asyncio
async def test_an_overlooked_amendment_is_pointed_out_once():
    evidence, documents = [*ORLA_PAGES, *NOTICE], texts(ORLA_PAGES, NOTICE)
    old = reply("The charge is £6,300.", ("E2", "The yearly charge is £6,300."))
    new = reply("The charge is £7,050.", ("E4", "The yearly charge is £7,050 from 1 May 2027."))
    corrected = Scripted(old, new)
    result = await ask(corrected, "What is the yearly charge of Orla Clinic?", evidence, documents)
    assert result.status == "answered" and "£7,050" in result.answer
    assert "E4" in corrected.calls[1]["messages"][-1]["content"]
    kept = await ask(Scripted(old, old), "What was the first yearly charge of Orla Clinic?", evidence, documents)
    assert kept.status == "answered" and "£6,300" in kept.answer


@pytest.mark.asyncio
@pytest.mark.parametrize("swapped", [False, True])
async def test_a_contradicting_document_is_pointed_out_whatever_the_order(swapped):
    evidence, documents = [*ORLA_PAGES, *REPORT], texts(ORLA_PAGES, REPORT)
    if swapped:
        evidence = evidence[::-1]
    position = {item["content"]: f"E{number}" for number, item in enumerate(evidence, 1)}
    four = (position[ORLA_PAGES[1]["content"]], FOUR[1])
    six = (position[REPORT[0]["content"]], "a breakdown is answered within 6 hours of the call")
    provider = Scripted(reply("Within 4 hours.", four),
                        reply("The contract says 4 hours, the report 6.", four, six, status="conflicting_evidence"))
    result = await ask(provider, "How fast is a breakdown answered at Orla Clinic?", evidence, documents)
    assert result.status == "conflicting_evidence" and six[0] in provider.calls[1]["messages"][-1]["content"]


@pytest.mark.asyncio
async def test_silence_is_not_a_contradiction():
    note = [{"content": "The clinic pays £12 for a lost badge at Orla.", "page_number": 1, "document_id": "n",
             "document_name": "n.pdf"}]
    badge = ("E4", "The clinic pays £12 for a lost badge at Orla.")
    provider = Scripted(reply("4 hours; the note does not mention it.", FOUR, badge, status="conflicting_evidence"),
                        reply("Within 4 hours.", FOUR))
    result = await ask(provider, "How fast is a breakdown answered at Orla Clinic?", [*ORLA_PAGES, *note], texts(ORLA_PAGES, note))
    assert result.status == "answered" and "E4" in provider.calls[1]["messages"][-1]["content"]


@pytest.mark.asyncio
async def test_words_that_name_the_document_do_not_decide_a_conflict():
    rules = [{"content": "Rules of the lake camp\n\nThese rules apply to every family that "
              "comes to the lake camp in summer, and they are read out on the first evening.\n\nThe lake camp costs £70 a stay.", "page_number": 1, "document_id": "r"}]
    letter = [{"content": "Letter\n\nDear parents of the lake camp, here is the news.\n\nThe stay costs £85.", "page_number": 1,
               "document_id": "l"}]
    both = reply("£70 or £85.", ("E1", "The lake camp costs £70 a stay."), ("E2", "The stay costs £85."),
                 status="conflicting_evidence")
    provider = Scripted(both)
    result = await ask(provider, "What does a stay at the lake camp cost?", [*rules, *letter], texts(rules, letter))
    assert result.status == "conflicting_evidence" and len(provider.calls) == 1


@pytest.mark.asyncio
async def test_a_figure_about_something_else_does_not_change_the_answer():
    note = [{"content": "Orla Clinic notes. The clinic calls its cleaners 3 hours before a visit.", "page_number": 1,
             "document_id": "n", "document_name": "n.pdf"}]
    provider = Scripted(reply("Within 4 hours.", FOUR))
    result = await ask(provider, "How fast is a breakdown answered at Orla Clinic?", [*ORLA_PAGES, *note], texts(ORLA_PAGES, note))
    assert result.status == "answered" and len(provider.calls) == 1


@pytest.mark.asyncio
async def test_conflicts_and_questions_keep_their_own_status():
    evidence, documents = [*ORLA_PAGES, *REPORT], texts(ORLA_PAGES, REPORT)
    six = ("E4", "a breakdown is answered within 6 hours of the call")
    both = reply("The contract says 4 hours, the report 6 hours.", FOUR, six, status="conflicting_evidence")
    assert (await ask(Scripted(both), "How fast is a breakdown answered at Orla?", evidence, documents)).status \
        == "conflicting_evidence"
    which = reply("Orla: 4 hours. Pendle: 9 hours. Which one?", FOUR, NINE, status="needs_clarification")
    assert (await ask(Scripted(which), "How fast is a breakdown answered?")).status == "needs_clarification"
    named = "Who waits longer for a breakdown, Orla or Pendle?"
    compared = Scripted(which, reply("Pendle: 9 hours, Orla: 4 hours.", FOUR, NINE))
    assert (await ask(compared, named)).status == "answered" and len(compared.calls) == 2
    one_sided = reply("4 hours, but others differ.", FOUR, status="conflicting_evidence")
    result = await ask(Scripted(one_sided, abstain()), "How fast is a breakdown answered at Orla?", evidence, documents)
    assert result.status == "insufficient_evidence"


# ─── Checks that used to refuse correct answers ──────────────────────────────
MEMO = [{"content": "12. Lift hours\n\nThe lift runs until 21:00 on weekdays.", "page_number": 1, "document_id": "m",
         "document_name": "Operating Memorandum No. 2"}]


@pytest.mark.parametrize("answer", [
    "Operating Memorandum No. 2 says that it runs until 21:00.",
    "E1 states 21:00.",
    "1) The lift runs on weekdays. 2) It stops at 21:00.",
    "According to section 12, it runs until 21:00.",
])
def test_numbers_that_name_something_are_not_claims(answer):
    text = reply(answer, ("E1", "The lift runs until 21:00 on weekdays."))
    assert grounded.validate_reply(text, MEMO)[0] == "answered"


@pytest.mark.parametrize("answer", [
    "Operating Memorandum No. 3 says 21:00.", "It runs until 21:00 on 2 floors.", "Section 14 says 21:00.", "It runs until 22:00.",
])
def test_other_numbers_still_are(answer):
    with pytest.raises(grounded.ContractError) as error:
        grounded.validate_reply(reply(answer, ("E1", "The lift runs until 21:00 on weekdays.")), MEMO)
    assert error.value.code == "unsupported_figure"


def test_the_repair_message_names_the_unsupported_figure():
    with pytest.raises(grounded.ContractError, match="22:00"):
        grounded.validate_reply(reply("It runs until 22:00.", ("E1", "The lift runs until 21:00 on weekdays.")), MEMO)


def test_an_id_used_as_a_word_becomes_a_page_reference():
    text = reply("E1 states 21:00.", ("E1", "The lift runs until 21:00 on weekdays."))
    _, answer, citations = grounded.validate_reply(text, MEMO)
    assert grounded.render(answer, citations, MEMO) == "[Source 1, Page 1] states 21:00."


@pytest.mark.parametrize("quote,found", [
    ("ouvre droit à quatre jours d'absence rémunée", True),  # one slip in a long word
    ("ouvre droit à cinq jours d'absence rémunérée", False),  # a changed number
    ("ouvre droit quatre jours d'absence rémunérée", False),  # a missing word
])
def test_a_slip_in_a_quote_is_replaced_by_the_document_spelling(quote, found):
    text = "Le décès d'un parent ouvre droit à quatre jours d'absence rémunérée."
    result = grounded.find_quote(quote, text)
    assert (result is not None) is found and (not found or result in text)
    assert grounded.find_quote("the tenant is authorised to sublet the whole unit",
                               "The tenant is unauthorised to sublet the whole unit.") is None


def test_the_schema_offers_every_status():
    assert grounded.response_schema(2)["properties"]["status"]["enum"] == list(grounded.REPLY_STATUSES)
    assert json.dumps(grounded.CHECK_SCHEMA)
