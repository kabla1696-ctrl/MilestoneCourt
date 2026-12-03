"""Offline test harness for MilestoneCourt.

The real `genlayer` module only exists inside the Studio/simulator runtime,
so these tests register a small stand-in module under the same name before
loading contracts/MilestoneCourt.py. The stand-in emulates exactly the runtime
surface the contract touches:

  - gl.Contract / gl.public.write[.payable] / gl.public.view : decorators
  - gl.message.sender_address / gl.message.value             : set per call
  - gl.nondet.web.render / gl.nondet.exec_prompt             : canned, test-set
  - gl.eq_principle.prompt_comparative                       : runs fn() once,
    i.e. consensus already reached — the contract code under test is identical
  - u256 / Address / TreeMap / allow_storage                 : plain stand-ins

What this proves (and what it does not): it proves the contract's own logic —
state transitions, guards, the verdict-to-payout binding, and the full
settle-and-withdraw path. It does NOT prove live validator consensus; that is
what tests/test_milestonecourt_chain.py does against the local simulator.
"""

import importlib.util
import sys
import types
import typing
from pathlib import Path

import pytest


# ---------------------------------------------------------------- stub runtime
TRANSFERS: list = []  # (to_address, amount) recorded by Address.emit_transfer


class u256(int):
    """Stand-in for the runtime u256 (plain int is enough for the logic)."""


class Address(str):
    """Stand-in for the runtime Address; records native transfers."""

    def emit_transfer(self, amount):
        TRANSFERS.append((str(self), int(amount)))


class TreeMap(dict):
    """Stand-in for the runtime TreeMap (a dict with .get defaults)."""


def _identity(fn):
    return fn


class _Write:
    def __call__(self, fn):
        return fn

    payable = staticmethod(_identity)


class _Public:
    def __init__(self):
        self.write = _Write()
        self.view = staticmethod(_identity)


class _Message:
    def __init__(self):
        self.sender_address = Address("0x0000000000000000000000000000000000000000")
        self.value = u256(0)


class _Web:
    def __init__(self, stub):
        self._stub = stub

    def render(self, url, mode="text"):
        self._stub.render_calls.append(url)
        return self._stub.page_text


class _Nondet:
    def __init__(self, stub):
        self.web = _Web(stub)
        self._stub = stub

    def exec_prompt(self, prompt, response_format="json"):
        self._stub.prompt_calls.append(prompt)
        return self._stub.llm_output


class _EqPrinciple:
    def __init__(self, stub):
        self._stub = stub

    def prompt_comparative(self, fn, principle=""):
        self._stub.principles.append(principle)
        return fn()


class _ContractBase:
    """Stand-in for gl.Contract.

    The real runtime provisions every annotated storage field (TreeMap,
    u256, Address) before the contract's __init__ runs. The stub does the
    same by wrapping __init__ at class creation: each annotation gets its
    empty value, then the contract's own __init__ body runs over it.
    """

    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__(**kwargs)
        orig_init = cls.__init__

        def wrapped(self, *args, **kwargs):
            for name, ann in getattr(cls, "__annotations__", {}).items():
                origin = typing.get_origin(ann) or ann
                if origin is TreeMap:
                    setattr(self, name, TreeMap())
                elif origin is u256:
                    setattr(self, name, u256(0))
                elif origin is Address:
                    setattr(self, name, Address("0x0000000000000000000000000000000000000000"))
            return orig_init(self, *args, **kwargs)

        cls.__init__ = wrapped


class _Gl:
    def __init__(self, stub):
        self.Contract = _ContractBase
        self.public = _Public()
        self.message = _Message()
        self.nondet = _Nondet(stub)
        self.eq_principle = _EqPrinciple(stub)


class GenLayerStub:
    """Holds the canned nondet answers and the call records for one test."""

    def __init__(self):
        self.page_text = "Example Domain. This domain is for use in documentation examples."
        self.llm_output = {
            "verdict": "RELEASE",
            "evidence_quote": "This domain is for use in documentation examples.",
            "reason": "The live page matches the acceptance criteria.",
        }
        self.render_calls: list = []
        self.prompt_calls: list = []
        self.principles: list = []

    def install(self):
        module = types.ModuleType("genlayer")
        module.gl = _Gl(self)
        module.u256 = u256
        module.Address = Address
        module.TreeMap = TreeMap
        module.allow_storage = _identity
        module.__all__ = ["gl", "u256", "Address", "TreeMap", "allow_storage"]
        sys.modules["genlayer"] = module
        return module


def load_contract(stub: GenLayerStub):
    stub.install()
    path = Path(__file__).resolve().parent.parent / "contracts" / "MilestoneCourt.py"
    spec = importlib.util.spec_from_file_location("milestonecourt_contract", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# ------------------------------------------------------------------- fixtures
CLIENT = Address("0x1111111111111111111111111111111111111111")
FREELANCER = Address("0x2222222222222222222222222222222222222222")
OUTSIDER = Address("0x3333333333333333333333333333333333333333")
STAKE = u256(1_000_000_000_000_000_000)  # 1 GEN, 18 decimals
URL = "https://example.com/"
CRITERIA = "This domain is a documentation placeholder with an IANA reference"
DEADLINE = u256(1_800_000_000)


@pytest.fixture
def stub():
    return GenLayerStub()


@pytest.fixture
def court(stub):
    """A fresh MilestoneCourt with a clean message context and ledger."""
    TRANSFERS.clear()
    module = load_contract(stub)
    contract = module.MilestoneCourt()
    contract.__gl_stub__ = stub  # test handle, not part of the contract
    contract.__gl_module__ = module
    return contract


def set_sender(court, who: Address, value: u256 = u256(0)):
    # The contract reads gl.message from the stubbed `genlayer` module.
    import genlayer

    genlayer.gl.message.sender_address = who
    genlayer.gl.message.value = value


def open_escrow(court, client=CLIENT, freelancer=FREELANCER, stake=STAKE):
    set_sender(court, client, stake)
    court.open_escrow(str(freelancer), URL, CRITERIA, DEADLINE)
    return "1"
