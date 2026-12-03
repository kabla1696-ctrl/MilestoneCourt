# MilestoneCourt

Freelance milestone escrow, settled by the GenLayer Internet Court.

A client locks payment for a milestone. A freelancer delivers work at a public
URL (a deployed site, a repo, a doc). GenLayer validators independently render
that live URL, judge it against the written acceptance criteria, and settle.
The verdict **is** the payout:

| Verdict | Payout |
| --- | --- |
| `RELEASE` | 100% of the escrow to the freelancer |
| `REFUND` | 100% of the escrow back to the client |

There is no split, no percentage, no basis-point value anywhere in the
contract. That is the whole point.

## Why this design

The author's earlier PageLatch submission was rejected for exactly one reason:
its `PARTIAL` verdict let validators accept payout values up to 500 basis
points apart while the selected value directly moved escrowed funds. The
steward invited a resubmission that binds the exact payout. MilestoneCourt
binds it structurally instead of numerically — there is no payout number to
bind. The equivalence principle names one field only:

> "The `verdict` field MUST be identical. evidence_quote and reason may differ
> in wording but must support the same verdict."

A source-level test (`test_contract_has_no_payout_number`) proves the contract
contains no `payout_bps`, no `10000`, and no `PARTIAL`. A verdict-binding test
proves that for either verdict the two credited balances sum to exactly the
escrow amount and one side is exactly zero. Garbage from the leader defaults
to `REFUND` — the conservative side, the client's money back.

## How to try it in minutes

### 1. Run the tests (no simulator, no funds, ~1 second)

```bash
python -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python -m pytest tests/test_milestonecourt_logic.py --no-cov -q
# 21 passed
```

Critical path only (open → deliver → adjudicate → withdraw, both verdicts):

```bash
.venv/bin/python -m pytest tests/test_milestonecourt_logic.py -k adjudicate --no-cov -q
# 8 passed
```

### 2. Open the demo page

```bash
cd frontend && python -m http.server 8931
# open http://127.0.0.1:8931
```

Press “Simulate adjudication” on either case. The simulation is labelled and
touches no chain. It uses the same two cases already proven to reach consensus
on Studio: the same live page (`https://example.com/`), opposite claims,
opposite verdicts.

### 3. Use the live contract (after Deploy below)

1. Connect MetaMask to the GenLayer Studio testnet.
2. Fill in freelancer address, deliverable URL, acceptance criteria, stake.
3. Click **1 · Open escrow** and confirm. Note the escrow ID.
4. As the freelancer, click **2 · Mark delivered**.
5. As either party, click **3 · Adjudicate** — validators judge the live page
   (takes about a minute).
6. Click **View escrow** to see the verdict, then **4 · Withdraw** to pull the
   funds.

## Deploy

1. Open https://studio.genlayer.com and deploy `contracts/MilestoneCourt.py`
   as-is (Studio-ready, no constructor args).
2. Copy the contract address into `frontend/config.js`
   (`CONTRACT_ADDRESS`), plus the chain id and RPC URL shown on Studio.
3. Run the two demo escrows on Studio and record the transaction hashes in
   `SUBMISSION-DRAFT.md`:
   - **RELEASE** — URL `https://example.com/`, criteria “This domain is a
     documentation placeholder with an IANA reference”, expect `RELEASE`.
   - **REFUND** — URL `https://example.com/`, criteria “This is the official
     White House website”, expect `REFUND`.
4. Record a short demo video walking through the six steps above.

## Tests

| Suite | File | Runs where | Result |
| --- | --- | --- | --- |
| Logic (offline) | `tests/test_milestonecourt_logic.py` | anywhere, plain pytest | **21 passed, 39 checks** |
| On-chain | `tests/test_milestonecourt_chain.py` | local simulator only | **4 written, skipped here** (no simulator) |

The on-chain suite needs a simulator at `127.0.0.1:4000`:

```bash
git clone https://github.com/genlayerlabs/genlayer-simulator
cd genlayer-simulator && ./run.sh   # see that repo's README
.venv/bin/python -m pytest tests/test_milestonecourt_chain.py --no-cov -q
# or: .venv/bin/gltest tests/test_milestonecourt_chain.py -q
```

It uses only `genlayer-test==0.1.1` helpers (`get_contract_factory`,
`create_accounts`, `default_account`). There are no `direct_*` fixtures in
0.1.1 — a test written against them cannot execute, which is exactly what
sank the earlier ClaimShield critical-path test. The offline suite exists so
the verdict logic is proven even without a simulator.

## Interface

| Method | Type | Description |
| --- | --- | --- |
| `open_escrow(freelancer, url, criteria, deadline)` | write · payable | Client locks the stake; status `OPEN` |
| `mark_delivered(escrow_id)` | write | Freelancer only; `OPEN`/`REFUND_REQUESTED` → `DELIVERED` |
| `request_refund(escrow_id)` | write | Client only; `OPEN` → `REFUND_REQUESTED` |
| `adjudicate(escrow_id)` | write | Either party; `DELIVERED`/`REFUND_REQUESTED` → `RELEASE`/`REFUND`, whole escrow credited |
| `withdraw()` | write | Pull credited balance |
| `get_escrow(escrow_id)` | view | Full escrow record |
| `get_balance(who)` | view | Internal balance |
| `get_next_id()` | view | Next escrow id |

Notes:

- The deadline is stored and shown to validators; the on-chain gate is the
  `DELIVERED` / `REFUND_REQUESTED` status, because the `genlayer-py`
  0.1.0 runtime surface exposes no block timestamp to contracts. A client
  can always force adjudication via `request_refund`; a freelancer can always
  contest by marking delivery first. No funds move except through
  `adjudicate`, and `adjudicate` moves all of them to exactly one side.
- The contract is a single file with no imports beyond `genlayer`,
  `dataclasses`, `json`, `typing` — nothing else to install to deploy it.

## Partner use case

Freelance marketplaces (Upwork, Fiverr, Contra) hold milestone payments in
escrow and resolve delivery disputes with in-house staff. MilestoneCourt is
that escrow with the dispute step replaced by the Internet Court: the
deliverable is a URL, the acceptance criteria are plain words, and five
validators — not one support agent — decide whether the work is really there.
It is one specific use case, not a generic escrow template.

## License

MIT
