"""The grounding check on its own (no database): which numbers count as supported."""

from decimal import Decimal

from coreops_api.chat.grounding import check_answer, known_values
from coreops_core.llm import Citation

REFUND = (
    "Any customer can cancel a purchase for any reason within 7 calendar days of delivery. "
    "Refunds are issued within 10 business days of the return being received."
)
SHIPPING = "Carriers collect parcels from the seller's address on business days."
ANSWER = "Customers can cancel for a change of mind within 7 calendar days of delivery."


def test_a_number_from_a_cited_chunk_is_grounded() -> None:
    citation = Citation(0, "within 7 calendar days of delivery", ANSWER)
    result = check_answer(ANSWER, set(), [citation], [REFUND, SHIPPING])
    assert result.ok and result.numbers_checked == 1


def test_the_same_number_without_a_citation_is_unsupported() -> None:
    result = check_answer(ANSWER, set(), [], [REFUND, SHIPPING])
    assert not result.ok and result.unsupported == ["7"]


def test_citing_a_different_chunk_does_not_ground_the_number() -> None:
    citation = Citation(1, "Carriers collect parcels", ANSWER)
    result = check_answer(ANSWER, set(), [citation], [REFUND, SHIPPING])
    assert result.unsupported == ["7"]


def test_small_counts_without_a_unit_are_still_allowed() -> None:
    result = check_answer("The top 5 states are listed.", set(), [], [])
    assert result.ok


def test_small_numbers_with_a_unit_need_a_source() -> None:
    for text in ("Refunds take 3 business days.", "A 10% voucher.", "Within 2 weeks."):
        assert not check_answer(text, set(), [], []).ok, text
    assert check_answer("A 10% voucher.", {Decimal("0.1")}, [], []).ok


def test_result_numbers_need_no_citation() -> None:
    known = known_values([Decimal("41999"), Decimal("0.0812")], [])
    assert check_answer("41,999 orders, 8.1% late.", known, [], []).ok


def test_a_citation_outside_the_sent_documents_is_bad() -> None:
    result = check_answer("See the policy.", set(), [Citation(5, "x", "y")], [REFUND])
    assert result.bad_citations == 1 and not result.ok
