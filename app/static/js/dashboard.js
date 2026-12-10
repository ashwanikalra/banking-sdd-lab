"use strict";

function renderProfile(customer) {
  document.getElementById("header-customer-name").textContent = customer.full_name;
  document.getElementById("greeting").textContent = "Welcome, " + customer.full_name;
  document.getElementById("profile-name").textContent = customer.full_name;
  document.getElementById("profile-email").textContent = customer.email;
  document.getElementById("profile-since").textContent = formatDate(customer.customer_since);
}

function createCardTile(card) {
  const item = document.createElement("li");
  const link = document.createElement("a");
  link.className = "card-tile";
  link.href = "/cards.html?card_id=" + encodeURIComponent(card.card_id);
  link.setAttribute(
    "aria-label",
    card.product_name + " ending " + card.last_four + ", " +
      STATUS_LABELS[card.status] + ". View card details.",
  );

  const top = document.createElement("div");
  top.className = "card-tile-top";
  const product = document.createElement("span");
  product.className = "card-tile-product";
  product.textContent = card.product_name;
  const badge = document.createElement("span");
  applyStatusBadge(badge, card.status);
  top.append(product, badge);

  const number = document.createElement("div");
  number.className = "card-tile-number mono";
  number.textContent = card.masked_number;

  const footer = document.createElement("div");
  footer.className = "card-tile-footer";
  const expiry = document.createElement("span");
  expiry.textContent = "Expires " + formatExpiry(card.expiry_month, card.expiry_year);
  const view = document.createElement("span");
  view.textContent = "View details →";
  footer.append(expiry, view);

  link.append(top, number, footer);
  item.append(link);
  return item;
}

function renderCards(cards) {
  const list = document.getElementById("card-list");
  list.replaceChildren(...cards.map(createCardTile));
  document.getElementById("no-cards").hidden = cards.length > 0;
}

async function loadDashboard() {
  try {
    const customer = await apiRequest("/customers/me");
    const cardList = await apiRequest(
      "/customers/" + encodeURIComponent(customer.customer_id) + "/cards",
    );
    renderProfile(customer);
    renderCards(cardList.cards);
    document.getElementById("loading").hidden = true;
    document.getElementById("content").hidden = false;
  } catch (error) {
    showPageError(error);
  }
}

loadDashboard();
