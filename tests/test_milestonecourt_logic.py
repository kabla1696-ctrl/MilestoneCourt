"""Layer A — offline logic tests for MilestoneCourt.

Runs anywhere with plain pytest: no simulator, no LLM, no funds.
The `genlayer` runtime is stubbed in conftest.py; the contract code under
test is the exact file deployed to Studio (contracts/MilestoneCourt.py).

Run:
  pytest tests/test_milestonecourt_logic.py --no-cov -q
Critical path only:
  pytest tests/test_milestonecourt_logic.py -k adjudicate --no-cov -q
"""

import pytest

from conftest import (
    TRANSFERS,
    CLIENT,
    FREELANCER,
    OUTSIDER,
    STAKE,
    URL,
    CRITERIA,
    DEADLINE,
    set_sender,
    open_escrow,
)


# ------------------------------------------------------------------- opening
def test_open_escrow_stores_record(court):
    open_escrow(court)
    rec = court.get_escrow("1")
    assert rec["client"] == str(CLIENT)
    assert rec["freelancer"] == str(FREELANCER)
    assert rec["url"] == URL
    assert rec["criteria"] == CRITERIA
    assert rec["amount"] == str(STAKE)
    assert rec["status"] == "OPEN"
    assert rec["verdict"] == ""
    assert court.get_next_id() == "2"


def test_open_escrow_rejects_zero_stake(court):
    set_sender(court, CLIENT, 0)
    with pytest.raises(Exception, match="non-zero stake"):
        court.open_escrow(str(FREELANCER), URL, CRITERIA, DEADLINE)


def test_open_escrow_rejects_bad_url(court):
    set_sender(court, CLIENT, STAKE)
    with pytest.raises(Exception, match="http"):
        court.open_escrow(str(FREELANCER), "ftp://example.com", CRITERIA, DEADLINE)


def test_open_escrow_rejects_short_criteria(court):
    set_sender(court, CLIENT, STAKE)
    with pytest.raises(Exception, match="too short"):
        court.open_escrow(str(FREELANCER), URL, "do it", DEADLINE)


# ------------------------------------------------------------------- delivery
def test_mark_delivered_only_freelancer(court):
    open_escrow(court)
    set_sender(court, CLIENT)
    with pytest.raises(Exception, match="only the freelancer"):
        court.mark_delivered("1")
    set_sender(court, OUTSIDER)
    with pytest.raises(Exception, match="only the freelancer"):
        court.mark_delivered("1")


def test_mark_delivered_moves_to_delivered(court):
    open_escrow(court)
    set_sender(court, FREELANCER)
    court.mark_delivered("1")
    assert court.get_escrow("1")["status"] == "DELIVERED"


def test_request_refund_only_client(court):
    open_escrow(court)
    set_sender(court, FREELANCER)
    with pytest.raises(Exception, match="only the client"):
        court.request_refund("1")
    set_sender(court, CLIENT)
    court.request_refund("1")
    assert court.get_escrow("1")["status"] == "REFUND_REQUESTED"


def test_request_refund_then_freelancer_can_still_deliver(court):
    """A refund request is a signal, not a seizure: delivery can still win."""
    open_escrow(court)
    set_sender(court, CLIENT)
    court.request_refund("1")
    set_sender(court, FREELANCER)
    court.mark_delivered("1")
    assert court.get_escrow("1")["status"] == "DELIVERED"


# --------------------------------------------------------------- adjudication
def test_adjudicate_requires_ready_status(court):
    open_escrow(court)
    set_sender(court, CLIENT)
    with pytest.raises(Exception, match="not ready"):
        court.adjudicate("1")


def test_adjudicate_only_party(court):
    open_escrow(court)
    set_sender(court, FREELANCER)
    court.mark_delivered("1")
    set_sender(court, OUTSIDER)
    with pytest.raises(Exception, match="only a party"):
        court.adjudicate("1")


def test_adjudicate_release_credits_freelancer_100_percent(court, stub):
    """CRITICAL PATH: delivered work -> RELEASE -> freelancer gets everything."""
    open_escrow(court)
    set_sender(court, FREELANCER)
    court.mark_delivered("1")
    stub.llm_output = {
        "verdict": "RELEASE",
        "evidence_quote": "This domain is for use in documentation examples.",
        "reason": "The live page matches the acceptance criteria.",
    }
    set_sender(court, CLIENT)
    court.adjudicate("1")

    rec = court.get_escrow("1")
    assert rec["status"] == "RELEASE"
    assert rec["verdict"] == "RELEASE"
    assert court.get_balance(str(FREELANCER)) == str(STAKE)
    assert court.get_balance(str(CLIENT)) == "0"

    set_sender(court, FREELANCER)
    court.withdraw()
    assert TRANSFERS == [(str(FREELANCER), int(STAKE))]
    assert court.get_balance(str(FREELANCER)) == "0"


def test_adjudicate_refund_credits_client_100_percent(court, stub):
    """CRITICAL PATH: undelivered work -> REFUND -> client gets everything."""
    open_escrow(court)
    set_sender(court, CLIENT)
    court.request_refund("1")
    stub.llm_output = {
        "verdict": "REFUND",
        "evidence_quote": "Example Domain",
        "reason": "The live page does not show the promised work.",
    }
    court.adjudicate("1")

    rec = court.get_escrow("1")
    assert rec["status"] == "REFUND"
    assert court.get_balance(str(CLIENT)) == str(STAKE)
    assert court.get_balance(str(FREELANCER)) == "0"

    court.withdraw()  # sender is still the client
    assert TRANSFERS == [(str(CLIENT), int(STAKE))]


def test_adjudicate_malformed_llm_output_defaults_to_refund(court, stub):
    """Garbage from the leader can never release funds: fail-safe is REFUND."""
    open_escrow(court)
    set_sender(court, FREELANCER)
    court.mark_delivered("1")
    stub.llm_output = "not json at all {{{"
    set_sender(court, CLIENT)
    court.adjudicate("1")

    assert court.get_escrow("1")["verdict"] == "REFUND"
    assert court.get_balance(str(CLIENT)) == str(STAKE)
    assert court.get_balance(str(FREELANCER)) == "0"


def test_adjudicate_unknown_verdict_defaults_to_refund(court, stub):
    open_escrow(court)
    set_sender(court, FREELANCER)
    court.mark_delivered("1")
    stub.llm_output = {"verdict": "PARTIAL", "payout_bps": 5000}
    set_sender(court, CLIENT)
    court.adjudicate("1")

    # Even a well-formed PARTIAL + payout number cannot move half the funds:
    # the parser drops every payout number and falls back to REFUND.
    assert court.get_escrow("1")["verdict"] == "REFUND"
    assert court.get_balance(str(CLIENT)) == str(STAKE)


def test_verdict_binding_invariant():
    """The PageLatch flaw, structurally impossible here.

    For either verdict, the two credited balances sum to exactly the escrow
    amount and one side is exactly zero. There is no split to disagree about.
    """
    import conftest

    for verdict, winner in (("RELEASE", FREELANCER), ("REFUND", CLIENT)):
        TRANSFERS.clear()
        fresh_stub = conftest.GenLayerStub()
        fresh_stub.llm_output = {"verdict": verdict}
        module = conftest.load_contract(fresh_stub)
        fresh = module.MilestoneCourt()
        open_escrow(fresh)
        set_sender(fresh, FREELANCER)
        fresh.mark_delivered("1")
        set_sender(fresh, CLIENT)
        fresh.adjudicate("1")

        to_freelancer = int(fresh.get_balance(str(FREELANCER)))
        to_client = int(fresh.get_balance(str(CLIENT)))
        assert to_freelancer + to_client == int(STAKE)
        assert (to_freelancer == 0) != (to_client == 0)  # exactly one is zero
        assert (to_freelancer if winner == FREELANCER else to_client) == int(STAKE)


def test_contract_has_no_payout_number():
    """Source-level guard: no basis-point / split arithmetic anywhere."""
    from pathlib import Path

    src = (Path(__file__).resolve().parent.parent / "contracts" / "MilestoneCourt.py").read_text()
    assert "payout_bps" not in src
    assert "10000" not in src
    assert "PARTIAL" not in src


def test_equivalence_principle_binds_only_the_verdict(court, stub):
    """The consensus principle names the verdict and no numeric tolerance."""
    open_escrow(court)
    set_sender(court, FREELANCER)
    court.mark_delivered("1")
    set_sender(court, CLIENT)
    court.adjudicate("1")

    assert len(stub.principles) == 1
    principle = stub.principles[0]
    assert "verdict" in principle and "identical" in principle
    for banned in ("bps", "basis", "500", "within", "tolerance", "payout"):
        assert banned not in principle.lower(), f"principle leaks a tolerance: {banned}"


def test_adjudicate_prompt_judges_live_page_against_criteria(court, stub):
    open_escrow(court)
    set_sender(court, FREELANCER)
    court.mark_delivered("1")
    set_sender(court, CLIENT)
    court.adjudicate("1")

    assert stub.render_calls == [URL]
    prompt = stub.prompt_calls[0]
    assert CRITERIA in prompt
    assert "Example Domain" in prompt  # the rendered page text reached the judge
    assert "RELEASE" in prompt and "REFUND" in prompt


# ------------------------------------------------------------------- withdraw
def test_withdraw_empty_raises(court):
    set_sender(court, CLIENT)
    with pytest.raises(Exception, match="nothing to withdraw"):
        court.withdraw()


def test_withdraw_only_once(court, stub):
    open_escrow(court)
    set_sender(court, FREELANCER)
    court.mark_delivered("1")
    set_sender(court, CLIENT)
    court.adjudicate("1")
    set_sender(court, FREELANCER)
    court.withdraw()
    with pytest.raises(Exception, match="nothing to withdraw"):
        court.withdraw()


def test_settled_escrow_cannot_be_readjudicated(court, stub):
    open_escrow(court)
    set_sender(court, FREELANCER)
    court.mark_delivered("1")
    set_sender(court, CLIENT)
    court.adjudicate("1")
    with pytest.raises(Exception, match="not ready"):
        court.adjudicate("1")
