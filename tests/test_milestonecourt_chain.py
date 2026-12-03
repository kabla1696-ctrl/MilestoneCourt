"""Layer B — on-chain tests for MilestoneCourt (gltest, local simulator).

These deploy the real contract to a GenLayer simulator and drive it through
the same calls a Studio deployment would see, including the consensus
adjudication path (real validators, real nondet web render + LLM judge).

Requires a running simulator (default http://127.0.0.1:4000/api).
Start one first — GenLayer's simulator runs via Docker, e.g.:

  git clone https://github.com/genlayerlabs/genlayer-simulator
  cd genlayer-simulator && ./run.sh          # see that repo's README

then run:

  gltest tests/test_milestonecourt_chain.py -q
  # or: pytest tests/test_milestonecourt_chain.py --no-cov -q

If no simulator is reachable these tests SKIP (they never fail for lack of
one). Layer A (tests/test_milestonecourt_logic.py) is the suite that runs
anywhere with plain pytest.

Only gltest 0.1.1 helpers are used here (get_contract_factory,
create_accounts, default_account). There are no direct_* fixtures in
genlayer-test 0.1.1 — a test written against them cannot execute, which is
exactly what sank the earlier ClaimShield critical-path test.
"""

import socket

import pytest
from gltest import create_accounts, default_account, get_contract_factory

SIMULATOR_HOST = "127.0.0.1"
SIMULATOR_PORT = 4000

URL = "https://example.com/"
RELEASE_CRITERIA = "This domain is a documentation placeholder with an IANA reference"
REFUND_CRITERIA = "This is the official White House website"
DEADLINE = 1_800_000_000
STAKE = 10**18  # 1 GEN


def _simulator_reachable() -> bool:
    try:
        with socket.create_connection((SIMULATOR_HOST, SIMULATOR_PORT), timeout=2):
            return True
    except OSError:
        return False


pytestmark = pytest.mark.skipif(
    not _simulator_reachable(),
    reason="no GenLayer simulator at 127.0.0.1:4000 — start one (see module docstring)",
)


@pytest.fixture(scope="module")
def court():
    factory = get_contract_factory("MilestoneCourt")
    return factory.deploy(account=default_account)


@pytest.fixture
def parties():
    client, freelancer = create_accounts(2)
    return client, freelancer


def open_escrow(court, client, freelancer, criteria=RELEASE_CRITERIA):
    return court.connect(client).open_escrow(
        args=[freelancer.address, URL, criteria, DEADLINE], value=STAKE
    )


def test_open_and_deliver(court, parties):
    client, freelancer = parties
    open_escrow(court, client, freelancer)
    court.connect(freelancer).mark_delivered(args=["1"])
    assert court.get_escrow(args=["1"])["status"] == "DELIVERED"


def test_adjudicate_release_pays_freelancer(court, parties):
    """CRITICAL PATH on-chain: delivered work -> RELEASE -> 100% to freelancer."""
    client, freelancer = parties
    open_escrow(court, client, freelancer, RELEASE_CRITERIA)
    court.connect(freelancer).mark_delivered(args=["1"])
    court.connect(client).adjudicate(args=["1"])
    rec = court.get_escrow(args=["1"])
    assert rec["status"] == "RELEASE"
    assert rec["verdict"] == "RELEASE"
    assert court.get_balance(args=[freelancer.address]) == str(STAKE)
    assert court.get_balance(args=[client.address]) == "0"
    court.connect(freelancer).withdraw()
    assert court.get_balance(args=[freelancer.address]) == "0"


def test_adjudicate_refund_pays_client(court, parties):
    """CRITICAL PATH on-chain: missing work -> REFUND -> 100% to client."""
    client, freelancer = parties
    open_escrow(court, client, freelancer, REFUND_CRITERIA)
    court.connect(client).request_refund(args=["1"])
    court.connect(client).adjudicate(args=["1"])
    rec = court.get_escrow(args=["1"])
    assert rec["status"] == "REFUND"
    assert court.get_balance(args=[client.address]) == str(STAKE)
    assert court.get_balance(args=[freelancer.address]) == "0"


def test_guards(court, parties):
    client, freelancer = parties
    outsider = create_accounts(1)[0]
    open_escrow(court, client, freelancer)
    with pytest.raises(Exception):
        court.connect(client).mark_delivered(args=["1"])  # only freelancer
    with pytest.raises(Exception):
        court.connect(outsider).adjudicate(args=["1"])  # only a party
    with pytest.raises(Exception):
        court.connect(client).adjudicate(args=["1"])  # not ready yet
