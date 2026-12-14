"use strict";

// The replacement flow: reason, review, confirmation. Fees, eligibility, and the effect on
// the existing card always come from the server (standard A2).

const REASON_LABELS = { LOST: "Lost", STOLEN: "Stolen", DAMAGED: "Damaged" };
const STEPS = ["reason", "review", "confirmation"];
const SUBMIT_LABEL = "Submit request";

const cardId = new URLSearchParams(window.location.search).get("card_id");
const state = { customerId: null, options: null, choice: null, busy: false };

const confirmCheckbox = document.getElementById("confirm-checkbox");
const submitButton = document.getElementById("submit-button");

function setText(id, text) {
  document.getElementById(id).textContent = text;
}

function cardPath(suffix) {
  return "/customers/" + encodeURIComponent(state.customerId) +
    "/cards/" + encodeURIComponent(cardId) + suffix;
}

function showStep(step) {
  clearMessage();
  STEPS.forEach((name) => {
    document.getElementById("step-" + name).hidden = name !== step;
  });
  document.getElementById(step + "-heading").focus();
}

// --- Wording -------------------------------------------------------------------

function formatFee(fee) {
  return fee.currency + " $" + fee.amount;
}

function reviewCardEffect(choice, card) {
  const ending = "card ending " + card.last_four;
  if (choice.card_effect === "DISABLED_AT_SUBMISSION") {
    return "Your " + ending + " will be permanently disabled as soon as you submit.";
  }
  return damagedCardEffect(ending, card.status);
}

function confirmedCardEffect(choice, card, cardStatus) {
  const ending = "card ending " + card.last_four;
  if (choice.card_effect === "DISABLED_AT_SUBMISSION") {
    return "Your " + ending + " has been permanently disabled.";
  }
  return damagedCardEffect(ending, cardStatus);
}

function damagedCardEffect(ending, cardStatus) {
  if (cardStatus === "BLOCKED") {
    return "Your " + ending + " will stay blocked unless you unblock it. " +
      "It will be permanently deactivated when your replacement card is activated.";
  }
  return "You can keep using your " + ending + " until your replacement card is activated. " +
    "It will then be permanently deactivated.";
}

function deliveryText(estimate, start) {
  return "Estimated delivery: " + estimate.min_business_days + "–" + estimate.max_business_days +
    " business days " + start + ", excluding weekends and Canadian statutory holidays. " +
    "This is an estimate, not a guarantee.";
}

function refusalMessage(error) {
  const detail = error.details[0] || {};
  if (error.code === "REPLACEMENT_ALREADY_REQUESTED") {
    return "A replacement has already been requested for this card (reference " +
      detail.reference + ").";
  }
  if (error.code === "NO_ELIGIBLE_ADDRESS") return NO_ELIGIBLE_ADDRESS_MESSAGE;
  if (detail.cause === "CARD_EXPIRED") return CARD_EXPIRED_MESSAGE;
  if (detail.cause === "CARD_STATUS") {
    return "This card can't be replaced because its status is " +
      STATUS_LABELS[detail.current_status] + ".";
  }
  return error.message;
}

// --- Steps ---------------------------------------------------------------------

function renderAddress(id, address) {
  const lines = [
    address.line1,
    address.line2,
    address.city + ", " + address.province + " " + address.postal_code,
    address.country,
  ].filter(Boolean);
  document.getElementById(id).replaceChildren(...lines.map((line) => {
    const element = document.createElement("div");
    element.textContent = line;
    return element;
  }));
}

function createReasonChoice(option) {
  const label = document.createElement("label");
  label.className = "choice";
  const input = document.createElement("input");
  input.type = "radio";
  input.name = "reason";
  input.value = option.reason;
  input.required = true;
  const text = document.createElement("span");
  text.textContent = REASON_LABELS[option.reason];
  label.append(input, text);
  return label;
}

function openReasonStep() {
  const { card, reasons } = state.options;
  setText("reason-card-name", card.product_name);
  setText("reason-card-number", card.masked_number);
  document.getElementById("reason-choices").replaceChildren(...reasons.map(createReasonChoice));
  showStep("reason");
}

function openReviewStep() {
  const { card, mailing_address: address, delivery_estimate: estimate } = state.options;
  setText("review-card-name", card.product_name);
  setText("review-card-number", card.masked_number);
  setText("review-reason", REASON_LABELS[state.choice.reason]);
  setText("review-fee", formatFee(state.choice.fee));
  setText("review-card-effect", reviewCardEffect(state.choice, card));
  renderAddress("review-address", address);
  setText("review-delivery", deliveryText(estimate, "after you submit your request"));
  confirmCheckbox.checked = false;
  submitButton.disabled = true;
  showStep("review");
}

function openConfirmationStep(confirmation) {
  const { card, mailing_address: address } = state.options;
  setText("confirmation-reference", confirmation.reference);
  setText("confirmation-submitted-at", new Date(confirmation.submitted_at).toLocaleString(
    undefined,
    { dateStyle: "long", timeStyle: "short" },
  ));
  setText("confirmation-reason", REASON_LABELS[confirmation.reason]);
  setText("confirmation-fee", formatFee(confirmation.fee));
  setText("confirmation-card-status", STATUS_LABELS[confirmation.card_status]);
  renderAddress("confirmation-address", address);
  setText(
    "confirmation-card-effect",
    confirmedCardEffect(state.choice, card, confirmation.card_status),
  );
  setText("confirmation-delivery", deliveryText(
    confirmation.delivery_estimate,
    "from the date you submitted your request",
  ));
  document.getElementById("confirmation-fee-note").hidden = Number(confirmation.fee.amount) === 0;
  showStep("confirmation");
}

// --- Submission ----------------------------------------------------------------

function setBusy(busy) {
  state.busy = busy;
  document.querySelectorAll("#review-form button, #review-form input").forEach((control) => {
    control.disabled = busy;
  });
  submitButton.textContent = busy ? "Please wait…" : SUBMIT_LABEL;
  submitButton.setAttribute("aria-busy", String(busy));
}

async function submitRequest() {
  if (state.busy || !confirmCheckbox.checked) return;

  clearMessage();
  setBusy(true);
  try {
    const confirmation = await apiRequest(cardPath("/replacement-requests"), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ reason: state.choice.reason, confirmed: confirmCheckbox.checked }),
    });
    setBusy(false);
    openConfirmationStep(confirmation);
  } catch (error) {
    setBusy(false);
    if (error.status === 409) {
      showPageError(new Error(refusalMessage(error)));
      return;
    }
    // The customer can try again. The message is above the form, so bring it into view.
    showMessage("error", error.message);
    submitButton.focus();
    document.getElementById("message").scrollIntoView({ block: "center" });
  }
}

// --- Page ----------------------------------------------------------------------

async function loadOptions() {
  if (!cardId) {
    showPageError(new Error("No card was selected. Return to the dashboard to choose a card."));
    return;
  }
  const cardPage = "/cards.html?card_id=" + encodeURIComponent(cardId);
  const backLink = document.getElementById("back-link");
  backLink.href = cardPage;
  backLink.textContent = "← Back to card details";
  document.querySelectorAll("[data-cancel]").forEach((button) => {
    button.addEventListener("click", () => window.location.assign(cardPage));
  });

  try {
    const customer = await apiRequest("/customers/me");
    state.customerId = customer.customer_id;
    setText("header-customer-name", customer.full_name);
    state.options = await apiRequest(cardPath("/replacement-options"));
  } catch (error) {
    showPageError(error.status === 409 ? new Error(refusalMessage(error)) : error);
    return;
  }
  document.getElementById("loading").hidden = true;
  document.getElementById("content").hidden = false;
  openReasonStep();
}

document.getElementById("reason-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const reason = new FormData(event.target).get("reason");
  state.choice = state.options.reasons.find((option) => option.reason === reason);
  if (state.choice) openReviewStep();
});
document.getElementById("review-form").addEventListener("submit", (event) => {
  event.preventDefault();
  submitRequest();
});
document.getElementById("change-reason-button").addEventListener("click", () => {
  showStep("reason");
});
confirmCheckbox.addEventListener("change", () => {
  submitButton.disabled = !confirmCheckbox.checked;
});

loadOptions();
