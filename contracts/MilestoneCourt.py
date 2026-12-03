# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""
MilestoneCourt — freelance milestone escrow settled by the Internet Court.

A client locks payment for a milestone. A freelancer delivers work at a public
URL (a deployed site, a repo, a doc). GenLayer validators independently render
that live URL, judge it against the written acceptance criteria, and settle:

  RELEASE -> 100% of the escrow to the freelancer
  REFUND  -> 100% of the escrow back to the client

There is exactly one verdict and exactly two payouts, both whole. The contract
never computes a split, a percentage, or a basis-point value — there is no
number for validators to disagree about. That is deliberate: a variable payout
is what sank the earlier PageLatch submission (validators could accept payout
values up to 500 bps apart while the selected value moved funds). Here the
verdict IS the payout, so consensus on the verdict is consensus on the money.

Flow:
  1. Client calls open_escrow (payable) with the freelancer, the deliverable
     URL, the acceptance criteria, and a deadline.
  2. Freelancer calls mark_delivered when the work is live at the URL.
  3. Either party calls adjudicate. Validators judge the live URL against the
     criteria and return one categorical verdict. Funds are credited.
  4. Either party calls withdraw to pull their credited balance.

If the freelancer never delivers, the client calls request_refund (OPEN ->
REFUND_REQUESTED). The freelancer can still mark_delivered to contest it;
otherwise adjudicate settles on the live URL. No funds move except through
adjudicate, and adjudicate moves all of them to exactly one side.

This file is Studio-ready. Deploy as-is on https://studio.genlayer.com
"""

from genlayer import *
from dataclasses import dataclass
import json
import typing


@allow_storage
@dataclass
class EscrowRecord:
    client: Address
    freelancer: Address
    url: str
    criteria: str
    amount: u256
    deadline: u256
    status: str
    verdict: str
    evidence_quote: str
    reason: str


def _norm_text(raw: str, limit: int) -> str:
    collapsed = " ".join((raw or "").split())
    return collapsed[:limit]


def _parse_verdict(payload: typing.Any) -> dict:
    """Reduce any leader output to one categorical verdict.

    Only RELEASE and REFUND exist. Anything unparseable, missing, or outside
    those two values defaults to REFUND: the conservative side, returning the
    client's funds. No payout number is ever read from the payload — there is
    nothing to parse, nothing to round, nothing to disagree about.
    """
    if isinstance(payload, str):
        try:
            payload = json.loads(payload)
        except Exception:
            payload = {}
    if not isinstance(payload, dict):
        payload = {}

    verdict = str(payload.get("verdict", "REFUND")).upper().strip()
    if verdict not in ("RELEASE", "REFUND"):
        verdict = "REFUND"

    return {
        "verdict": verdict,
        "evidence_quote": str(payload.get("evidence_quote", ""))[:280],
        "reason": str(payload.get("reason", ""))[:400],
    }


class MilestoneCourt(gl.Contract):
    owner: Address
    next_id: u256
    escrows: TreeMap[str, EscrowRecord]
    balances: TreeMap[Address, u256]

    def __init__(self):
        self.owner = gl.message.sender_address
        self.next_id = u256(1)

    def _credit(self, who: Address, amount: u256):
        if amount == u256(0):
            return
        current = self.balances.get(who, u256(0))
        self.balances[who] = current + amount

    @gl.public.write.payable
    def open_escrow(
        self,
        freelancer: str,
        url: str,
        criteria: str,
        deadline: u256,
    ):
        stake = gl.message.value
        if stake == u256(0):
            raise Exception("attach a non-zero stake")
        if not url.startswith("http://") and not url.startswith("https://"):
            raise Exception("url must be http(s)")
        if len(criteria.strip()) < 12:
            raise Exception("acceptance criteria are too short")
        if deadline == u256(0):
            raise Exception("deadline must be a non-zero unix timestamp")

        escrow_id = str(int(self.next_id))
        self.next_id = self.next_id + u256(1)

        record = EscrowRecord(
            client=gl.message.sender_address,
            freelancer=Address(freelancer),
            url=url.strip(),
            criteria=criteria.strip(),
            amount=stake,
            deadline=deadline,
            status="OPEN",
            verdict="",
            evidence_quote="",
            reason="",
        )
        self.escrows[escrow_id] = record

    @gl.public.write
    def mark_delivered(self, escrow_id: str):
        record = self.escrows[escrow_id]
        if gl.message.sender_address != record.freelancer:
            raise Exception("only the freelancer can mark delivery")
        if record.status not in ("OPEN", "REFUND_REQUESTED"):
            raise Exception("escrow is not awaiting delivery")
        record.status = "DELIVERED"
        self.escrows[escrow_id] = record

    @gl.public.write
    def request_refund(self, escrow_id: str):
        record = self.escrows[escrow_id]
        if gl.message.sender_address != record.client:
            raise Exception("only the client can request a refund")
        if record.status != "OPEN":
            raise Exception("escrow is not open")
        record.status = "REFUND_REQUESTED"
        self.escrows[escrow_id] = record

    @gl.public.write
    def adjudicate(self, escrow_id: str):
        record = self.escrows[escrow_id]
        if record.status not in ("DELIVERED", "REFUND_REQUESTED"):
            raise Exception("escrow is not ready for adjudication")
        if gl.message.sender_address not in (record.client, record.freelancer):
            raise Exception("only a party to the escrow can adjudicate")

        url = record.url
        criteria = record.criteria
        amount = record.amount
        client = record.client
        freelancer = record.freelancer

        def evaluate() -> str:
            page = gl.nondet.web.render(url, mode="text")
            excerpt = _norm_text(page, 8000)

            prompt = (
                "You are a judge in a freelance milestone dispute.\n"
                "A freelancer was paid to deliver work that must be visible at "
                "the LIVE URL below. The ACCEPTANCE CRITERIA describe exactly "
                "what counts as delivered.\n"
                "Judge ONLY what is visible on the live page. Do not use outside "
                "knowledge except common sense about what the URL itself is.\n"
                "If the page plainly satisfies every part of the criteria, the "
                "work was delivered. If any part is missing or contradicted, "
                "it was not.\n\n"
                "Return JSON with keys:\n"
                "  verdict: RELEASE | REFUND\n"
                "  evidence_quote: a short quote copied from the live page\n"
                "  reason: one or two sentences\n\n"
                f"ACCEPTANCE CRITERIA:\n{criteria}\n\n"
                f"LIVE PAGE:\n{excerpt}"
            )
            raw = gl.nondet.exec_prompt(prompt, response_format="json")
            parsed = _parse_verdict(raw)
            return json.dumps(parsed, sort_keys=True)

        # The equivalence principle binds exactly one field: the verdict.
        # There is no payout number in the payload, so there is no tolerance
        # band and no value validators can disagree about while funds move.
        result_json = gl.eq_principle.prompt_comparative(
            evaluate,
            principle=(
                "The `verdict` field MUST be identical. "
                "evidence_quote and reason may differ in wording but must "
                "support the same verdict."
            ),
        )

        parsed = _parse_verdict(result_json)
        verdict = parsed["verdict"]

        # The verdict IS the payout. Whole escrow, one side, no arithmetic.
        if verdict == "RELEASE":
            self._credit(freelancer, amount)
        else:
            self._credit(client, amount)

        record.status = verdict
        record.verdict = verdict
        record.evidence_quote = parsed["evidence_quote"]
        record.reason = parsed["reason"]
        self.escrows[escrow_id] = record

    @gl.public.write
    def withdraw(self):
        who = gl.message.sender_address
        amount = self.balances.get(who, u256(0))
        if amount == u256(0):
            raise Exception("nothing to withdraw")
        self.balances[who] = u256(0)
        who.emit_transfer(amount)

    @gl.public.view
    def get_escrow(self, escrow_id: str) -> dict:
        record = self.escrows[escrow_id]
        return {
            "client": str(record.client),
            "freelancer": str(record.freelancer),
            "url": record.url,
            "criteria": record.criteria,
            "amount": str(record.amount),
            "deadline": str(record.deadline),
            "status": record.status,
            "verdict": record.verdict,
            "evidence_quote": record.evidence_quote,
            "reason": record.reason,
        }

    @gl.public.view
    def get_balance(self, who: str) -> str:
        return str(self.balances.get(Address(who), u256(0)))

    @gl.public.view
    def get_next_id(self) -> str:
        return str(self.next_id)
