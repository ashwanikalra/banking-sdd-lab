"use strict";

const ACTION_CONFIG = {
  BLOCK: { path: "block", verb: "Block", result: "is now blocked" },
  UNBLOCK: { path: "unblock", verb: "Unblock", result: "is now active" },
};

const state = { customerId: null, card: null, busy: false };

function renderCard(card) {
  state.card = card;
  document.getElementById("card-heading").textContent = card.product_name;
  applyStatusBadge(document.getElementById("card-status"), card.status);
  document.getElementById("card-number").textContent = card.masked_number;
  document.getElementById("card-expiry").textContent =
    formatExpiry(card.expiry_month, card.expiry_year);
  document.getElementById("card-status-text").textContent = STATUS_LABELS[card.status];

  // Controls follow the server-provided available_actions (standard A2).
  const actions = card.available_actions;
  document.getElementById("block-button").hidden = !actions.includes("BLOCK");
  document.getElementById("unblock-button").hidden = !actions.includes("UNBLOCK");
  document.getElementById("inactive-note").hidden = card.status !== "INACTIVE";
  document.getElementById("replaced-note").hidden = card.status !== "REPLACED";
}

function replacementNote(eligibility) {
  if (eligibility.active_request) {
    const { reference, submitted_at: submittedAt } = eligibility.active_request;
    return "A replacement was requested on " + formatTimestampDate(submittedAt) +
      " (reference " + reference + ").";
  }
  if (eligibility.unavailable_cause === "CARD_EXPIRED") return CARD_EXPIRED_MESSAGE;
  if (eligibility.unavailable_cause === "NO_ELIGIBLE_ADDRESS") return NO_ELIGIBLE_ADDRESS_MESSAGE;
  return "";
}

function renderReplacement(eligibility) {
  const link = document.getElementById("replace-link");
  link.href = "/replace-card.html?card_id=" + encodeURIComponent(state.card.card_id);
  link.hidden = !eligibility.eligible;

  const note = document.getElementById("replacement-note");
  note.textContent = replacementNote(eligibility);
  note.hidden = !note.textContent;
}

// The card and its block and unblock controls stay available if this fails.
async function loadReplacement() {
  try {
    renderReplacement(await apiRequest(
      "/customers/" + encodeURIComponent(state.customerId) +
        "/cards/" + encodeURIComponent(state.card.card_id) + "/replacement-eligibility",
    ));
  } catch (error) {
    showMessage("error", error.message);
  }
}

function setBusy(button, busy) {
  state.busy = busy;
  document.querySelectorAll(".actions .button").forEach((b) => { b.disabled = busy; });
  if (busy) {
    button.dataset.label = button.textContent;
    button.textContent = "Please wait…";
    button.setAttribute("aria-busy", "true");
  } else if (button.dataset.label) {
    button.textContent = button.dataset.label;
    button.removeAttribute("aria-busy");
  }
}

async function performAction(action, button) {
  if (state.busy || !state.card) return;
  const config = ACTION_CONFIG[action];
  const ending = "card ending " + state.card.last_four;
  if (!window.confirm(config.verb + " " + ending + "?")) return;

  clearMessage();
  setBusy(button, true);
  try {
    const card = await apiRequest(
      "/customers/" + encodeURIComponent(state.customerId) +
        "/cards/" + encodeURIComponent(state.card.card_id) + "/" + config.path,
      { method: "POST" },
    );
    renderCard(card);
    showMessage("success", "Card ending " + card.last_four + " " + config.result + ".");
  } catch (error) {
    showMessage("error", error.message);
  } finally {
    setBusy(button, false);
  }
}

async function loadCard() {
  const cardId = new URLSearchParams(window.location.search).get("card_id");
  if (!cardId) {
    showPageError(new Error("No card was selected. Return to the dashboard to choose a card."));
    return;
  }
  try {
    const customer = await apiRequest("/customers/me");
    state.customerId = customer.customer_id;
    document.getElementById("header-customer-name").textContent = customer.full_name;
    const card = await apiRequest(
      "/customers/" + encodeURIComponent(customer.customer_id) +
        "/cards/" + encodeURIComponent(cardId),
    );
    renderCard(card);
    document.getElementById("loading").hidden = true;
    document.getElementById("content").hidden = false;
  } catch (error) {
    showPageError(error);
    return;
  }
  await loadReplacement();
}

const blockButton = document.getElementById("block-button");
const unblockButton = document.getElementById("unblock-button");
blockButton.addEventListener("click", () => performAction("BLOCK", blockButton));
unblockButton.addEventListener("click", () => performAction("UNBLOCK", unblockButton));

loadCard();
