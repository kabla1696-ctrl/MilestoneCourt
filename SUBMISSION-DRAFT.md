# SUBMISSION DRAFT — DO NOT SUBMIT YET

Mission 101 "Building the Internet Court" — ends Dec 13, 2026.
Stewards review in 5–7 business days. Max 3 submissions per mission.

## Title

MilestoneCourt — freelance milestone escrow settled by the Internet Court

## Description (draft)

Freelance marketplaces hold milestone payments in escrow and settle delivery
disputes with in-house staff. MilestoneCourt replaces that step with the
Internet Court: a client locks payment, a freelancer delivers work at a public
URL, and validators judge the live page against written acceptance criteria.
The verdict is the payout — RELEASE pays the freelancer 100%, REFUND returns
the client 100%. There is no split and no payout number for validators to
disagree about, which is the exact flaw that sank my earlier PageLatch
submission; this contract binds the payout structurally, by having only two
whole payouts.

Try it in minutes: the README has numbered steps, a simulated demo on the
frontend, and two live cases on Studio that reach opposite verdicts on the
same page. Tests: 21 offline checks green, plus 4 on-chain checks against
the local simulator.

## Links

- Repo: https://github.com/kabla1696-ctrl/MilestoneCourt — TODO: create + push (PC step, saved GitHub login is stale)
- Live demo: TODO — deploy frontend (Vercel or GitHub Pages) after the contract deploys
- Demo video: TODO — record after deploy (walkthrough, ~2 min)
- Studio contract: TODO — deploy contracts/MilestoneCourt.py on https://studio.genlayer.com
- Studio transaction hashes (fill after the demo runs):
  - Deploy: TODO
  - RELEASE escrow (example.com, documentation-placeholder criteria): open TODO / adjudicate TODO
  - REFUND escrow (example.com, White House criteria): open TODO / adjudicate TODO

## PC-phase checklist (needs his wallet / accounts — do not do from the VM)

1. Push this repo to github.com/kabla1696-ctrl/MilestoneCourt (his PC GitHub session; the VM's saved login is stale).
2. Deploy contracts/MilestoneCourt.py on Studio from his connected wallet 0x7a37…2c2a; copy the address into frontend/config.js.
3. Run the two demo escrows on Studio; paste the tx hashes above.
4. Deploy the frontend (Vercel or GitHub Pages); paste the URL above.
5. Record the demo video; paste the link above.
6. Submit on https://portal.genlayer.foundation/mission/101 with this title + description + links. Then watch for the steward review (5–7 business days) and reply to any request for information within 14 days — the FootballBets rejection was a 14-day silence.
