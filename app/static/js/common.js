"use strict";

// Shared helpers for the portal pages. API data is only ever inserted with
// textContent or DOM APIs, never innerHTML (standard C8).

const API_BASE = "/api/v1";
const NETWORK_ERROR_MESSAGE = "Unable to reach the server. Please try again.";
const CARD_EXPIRED_MESSAGE =
  "This card has expired and can't be replaced here. Please use the card renewal process.";
const NO_ELIGIBLE_ADDRESS_MESSAGE =
  "This card can't be replaced here because we don't have a registered Canadian mailing address " +
  "for you. Please update your address through the bank's address-update process.";

class ApiError extends Error {
  constructor(message, code, status, details = []) {
    super(message);
    this.code = code;
    this.status = status;
    this.details = details;
  }
}

async function apiRequest(path, options = {}) {
  let response;
  try {
    response = await fetch(API_BASE + path, {
      ...options,
      headers: { Accept: "application/json", ...(options.headers || {}) },
    });
  } catch {
    throw new ApiError(NETWORK_ERROR_MESSAGE, "NETWORK_ERROR", 0);
  }

  let body = null;
  try {
    body = await response.json();
  } catch {
    body = null;
  }

  if (!response.ok) {
    const error = body && body.error;
    throw new ApiError(
      (error && error.message) || "Something went wrong. Please try again.",
      (error && error.code) || "UNKNOWN_ERROR",
      response.status,
      (error && error.details) || [],
    );
  }
  return body;
}

function showMessage(type, text) {
  const el = document.getElementById("message");
  el.className = "message message-" + type;
  el.textContent = text;
  el.hidden = false;
}

function clearMessage() {
  const el = document.getElementById("message");
  el.hidden = true;
  el.textContent = "";
}

const STATUS_LABELS = {
  ACTIVE: "Active",
  BLOCKED: "Blocked",
  INACTIVE: "Inactive",
  REPLACED: "Replaced",
};

function applyStatusBadge(el, status) {
  el.className = "badge badge-" + status.toLowerCase();
  el.textContent = STATUS_LABELS[status] || status;
}

function formatExpiry(month, year) {
  return String(month).padStart(2, "0") + "/" + String(year).slice(-2);
}

function formatDate(isoDate) {
  const [year, month, day] = isoDate.split("-").map(Number);
  return new Date(year, month - 1, day).toLocaleDateString(undefined, {
    year: "numeric",
    month: "long",
    day: "numeric",
  });
}

// For a date and time with a time zone. formatDate is for dates without a time.
function formatTimestampDate(isoTimestamp) {
  return new Date(isoTimestamp).toLocaleDateString(undefined, {
    year: "numeric",
    month: "long",
    day: "numeric",
  });
}

function showPageError(error) {
  document.getElementById("loading").hidden = true;
  document.getElementById("content").hidden = true;
  showMessage("error", error.message || NETWORK_ERROR_MESSAGE);
}
