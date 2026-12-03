// MilestoneCourt demo + live contract wiring.
// Simulated cases are labelled as such and touch no chain.
// Live calls need MetaMask + a deployed address in config.js.

const ABI = [
  "function open_escrow(string freelancer, string url, string criteria, uint256 deadline) payable",
  "function mark_delivered(string escrow_id)",
  "function request_refund(string escrow_id)",
  "function adjudicate(string escrow_id)",
  "function withdraw()",
  "function get_escrow(string escrow_id) view returns (tuple(address client, address freelancer, string url, string criteria, uint256 amount, uint256 deadline, string status, string verdict, string evidence_quote, string reason))",
  "function get_balance(string who) view returns (string)",
  "function get_next_id() view returns (string)",
];

const SIMULATED = {
  release: {
    verdict: "RELEASE",
    evidence_quote: "This domain is for use in documentation examples without needing permission.",
    reason: "The page explicitly says the domain is for documentation examples, which matches a documentation placeholder.",
    payout: "freelancer receives 100% of the escrow",
  },
  refund: {
    verdict: "REFUND",
    evidence_quote: "Example Domain",
    reason: "The live page is a generic placeholder for documentation examples and contains no content or branding related to the White House.",
    payout: "client receives 100% of the escrow",
  },
};

function simulate(kind) {
  const out = SIMULATED[kind];
  document.getElementById("sim-out").textContent =
    "SIMULATED — no chain, no funds.\n" + JSON.stringify(out, null, 2);
}

function log(msg) {
  document.getElementById("log").textContent = msg;
}

function deployed() {
  const cfg = window.MILESTONE_CONFIG || {};
  return cfg.CONTRACT_ADDRESS && cfg.CONTRACT_ADDRESS !== "0x0000000000000000000000000000000000000000";
}

async function contract(readOnly) {
  if (!deployed()) {
    log("Not deployed yet: deploy contracts/MilestoneCourt.py on Studio and set CONTRACT_ADDRESS in config.js (see README, “Deploy”).");
    return null;
  }
  if (typeof window.ethers === "undefined") {
    log("ethers.js failed to load (needs network for the CDN). Check your connection and reload.");
    return null;
  }
  if (readOnly) {
    const provider = new window.ethers.JsonRpcProvider(
      window.MILESTONE_CONFIG.RPC_URL || undefined
    );
    return new window.ethers.Contract(window.MILESTONE_CONFIG.CONTRACT_ADDRESS, ABI, provider);
  }
  if (!window.ethereum) {
    log("MetaMask not found — install it and switch to the GenLayer Studio testnet.");
    return null;
  }
  const provider = new window.ethers.BrowserProvider(window.ethereum);
  const signer = await provider.getSigner();
  return new window.ethers.Contract(window.MILESTONE_CONFIG.CONTRACT_ADDRESS, ABI, signer);
}

const val = (id) => document.getElementById(id).value.trim();

async function openEscrow() {
  const c = await contract(false);
  if (!c) return;
  try {
    const tx = await c.open_escrow(val("f-freelancer"), val("f-url"), val("f-criteria"), BigInt(val("f-deadline")), {
      value: window.ethers.parseEther(val("f-amount") || "1"),
    });
    log("open_escrow sent: " + tx.hash + "\nWaiting for finality…");
    await tx.wait();
    log("Escrow opened. Tx: " + tx.hash);
  } catch (e) { log("open_escrow failed: " + (e.reason || e.message)); }
}

async function markDelivered() {
  const c = await contract(false);
  if (!c) return;
  try {
    const tx = await c.mark_delivered(val("f-id"));
    log("mark_delivered sent: " + tx.hash);
    await tx.wait();
    log("Marked delivered. Tx: " + tx.hash);
  } catch (e) { log("mark_delivered failed: " + (e.reason || e.message)); }
}

async function adjudicate() {
  const c = await contract(false);
  if (!c) return;
  try {
    const tx = await c.adjudicate(val("f-id"));
    log("adjudicate sent: " + tx.hash + "\nValidators are judging the live page — this takes a minute…");
    await tx.wait();
    log("Adjudicated. Tx: " + tx.hash + "\nPress “View escrow” to see the verdict.");
  } catch (e) { log("adjudicate failed: " + (e.reason || e.message)); }
}

async function withdraw() {
  const c = await contract(false);
  if (!c) return;
  try {
    const tx = await c.withdraw();
    log("withdraw sent: " + tx.hash);
    await tx.wait();
    log("Withdrawn. Tx: " + tx.hash);
  } catch (e) { log("withdraw failed: " + (e.reason || e.message)); }
}

async function requestRefund() {
  const c = await contract(false);
  if (!c) return;
  try {
    const tx = await c.request_refund(val("f-id"));
    log("request_refund sent: " + tx.hash);
    await tx.wait();
    log("Refund requested. Tx: " + tx.hash);
  } catch (e) { log("request_refund failed: " + (e.reason || e.message)); }
}

async function viewEscrow() {
  const c = await contract(true);
  if (!c) return;
  try {
    const rec = await c.get_escrow(val("f-id"));
    log(JSON.stringify(rec, (k, v) => (typeof v === "bigint" ? v.toString() : v), 2));
  } catch (e) { log("view failed: " + (e.reason || e.message)); }
}

// Show the live banner state as soon as the page loads.
window.addEventListener("DOMContentLoaded", () => {
  if (deployed()) {
    const b = document.getElementById("deploy-banner");
    b.classList.add("live");
    b.innerHTML = "<strong>Live.</strong> Contract: <code>" +
      window.MILESTONE_CONFIG.CONTRACT_ADDRESS +
      "</code> — the buttons below send real transactions.";
  }
});
