const byId = (id) => document.getElementById(id);
const screenIds = ["catalog", "detail", "payment", "receipt", "trending", "account", "history", "admin"];
const money = new Intl.NumberFormat(undefined, { style: "currency", currency: "USD" });
let token = sessionStorage.getItem("ticketing_token");
let user;
let activeEvent;
let activeEventId;
let registrationTimer;
let catalogController;
let paymentDraft;
let events = [];
let tickets = [];
const eventDateFields = ["starts_at", "ends_at", "registration_starts_at", "registration_ends_at"];

function make(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function tell(text = "", isError = false) {
  const notice = byId("notice");
  notice.textContent = text;
  notice.dataset.error = String(isError);
  notice.hidden = !text;
}

async function request(path, options = {}, responseType = "json") {
  const headers = { ...options.headers };
  if (token) headers.Authorization = "Bearer " + token;
  if (options.body) headers["Content-Type"] = "application/json";
  const response = await fetch(path, { ...options, headers });
  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    const details = error.detail;
    throw new Error(Array.isArray(details)
      ? details.map((detail) => detail.loc.at(-1) + " " + detail.msg).join(". ")
      : details || "The request failed.");
  }
  return { data: await response[responseType](), response };
}

function setView(view) {
  for (const id of screenIds) byId(id).hidden = id !== view;
}

function updateNavigation() {
  byId("account-link").hidden = Boolean(user);
  byId("history-link").hidden = !user;
  byId("sign-out").hidden = !user;
  byId("admin-link").hidden = user?.role !== "admin";
}

function post(path, values, method = "POST") {
  return request(path, { method, body: JSON.stringify(values) });
}

function formValues(form) {
  return Object.fromEntries(new FormData(form));
}

function wireForm(id, action) {
  byId(id).addEventListener("submit", async (event) => {
    event.preventDefault();
    const form = event.currentTarget;
    const button = form.querySelector("button[type='submit'], button:not([type])");
    if (button.disabled) return;
    button.disabled = true;
    tell();
    try {
      await action(form);
    } catch (error) {
      tell(error.message, true);
    } finally {
      button.disabled = false;
    }
  });
}

function eventButton(event, label) {
  const button = make("button", label);
  button.type = "button";
  button.addEventListener("click", () => navigate("detail", event.id));
  return button;
}

const prices = (cents) => money.format(cents / 100);
const date = (value) => new Date(value).toLocaleString(undefined, {
  dateStyle: "medium", timeStyle: "short",
});
const option = (label, value) => new Option(label, value);

async function loadCatalog() {
  catalogController?.abort();
  catalogController = new AbortController();
  const { signal } = catalogController;
  const filters = Object.entries(formValues(byId("search")))
    .map(([name, value]) => [name, value.trim()]).filter(([, value]) => value);
  let data;
  try {
    ({ data } = await request("/events?" + new URLSearchParams(filters), { signal }));
  } catch (error) {
    if (signal.aborted) return;
    throw error;
  }
  if (signal.aborted) return;
  const cards = data.map((event) => {
    const card = make("article", undefined, "card");
    card.append(make("p", event.category, "muted"), make("h2", event.title),
      make("p", date(event.starts_at) + " · " + event.venue.name),
      make("p", event.min_price_cents === null ? "No ticket types"
        : "From " + prices(event.min_price_cents) + " · " + event.remaining + " remaining"),
      eventButton(event, "View event"));
    return card;
  });
  byId("catalog-results").replaceChildren(...(cards.length ? cards : [make("p", "No matching events.")]));
}

function renderContent(content) {
  const nodes = [];
  if (content?.description) nodes.push(make("p", content.description));
  for (const [field, label, format] of [
    ["tags", "Tags", (value) => value],
    ["speakers", "Speakers", (value) => value.name + (value.organization ? " · " + value.organization : "")],
    ["schedule", "Schedule", (value) => [value.time, value.session, value.room].filter(Boolean).join(" · ")],
    ["performers", "Performers", (value) => value],
    ["genres", "Genres", (value) => value],
    ["materials", "Materials", (value) => value],
    ["teams", "Teams", (value) => value],
  ]) {
    if (content?.[field]?.length) {
      const list = make("ul");
      list.append(...content[field].map((value) => make("li", format(value))));
      nodes.push(make("h2", label), list);
    }
  }
  if (content?.ageRestriction > 0) nodes.push(make("p", "Minimum age " + content.ageRestriction));
  if (content?.league) nodes.push(make("p", content.league));
  byId("detail-content").replaceChildren(...nodes);
}

async function loadDetail(eventId) {
  const { data: event, response } = await request("/events/" + eventId);
  if (activeEventId !== eventId) return;
  activeEvent = event;
  const cache = response.headers.get("X-Cache");
  byId("detail-title").textContent = event.title;
  byId("detail-meta").textContent = [date(event.starts_at), event.venue.name, cache && "Cache " + cache]
    .filter(Boolean).join(" · ");
  renderContent(event.content);
  renderTable("detail-tickets", ["Ticket type", "Price", "Remaining"],
    event.ticket_types.map((ticket) => [ticket.name, prices(ticket.price_cents), ticket.remaining]));
  const available = event.ticket_types.filter((ticket) => ticket.remaining > 0);
  byId("checkout").elements.ticket_type_id.replaceChildren(...available.map((ticket) => (
    option(ticket.name + " · " + prices(ticket.price_cents), ticket.id)
  )));
  byId("registration-window").textContent = "Registration: " + date(event.registration_starts_at)
    + " to " + date(event.registration_ends_at);
  showRegistrationStatus(event, available.length > 0);
  byId("review").hidden = !user;
  const reviews = event.content?.reviews || [];
  byId("detail-reviews").replaceChildren(...(reviews.length
    ? reviews.map((review) => make("p", review.rating + "/5 · " + review.comment))
    : [make("p", "No reviews yet.")]));
}

function showRegistrationStatus(event, hasTickets) {
  clearTimeout(registrationTimer);
  if (activeEventId !== event.id || byId("detail").hidden) return;
  const now = Date.now();
  const opens = Date.parse(event.registration_starts_at);
  const closes = Date.parse(event.registration_ends_at);
  const open = opens <= now && now < closes;
  const message = byId("checkout-availability");
  message.textContent = now < opens ? "Registration opens " + date(event.registration_starts_at) + "."
    : !open ? "Registration is closed." : !hasTickets ? "No tickets available." : "";
  message.hidden = !message.textContent;
  byId("checkout").hidden = !user || !hasTickets || !open;
  byId("checkout-sign-in").hidden = Boolean(user) || !hasTickets || !open;
  const nextChange = now < opens ? opens : closes;
  if (nextChange > now) {
    registrationTimer = setTimeout(() => showRegistrationStatus(event, hasTickets),
      Math.min(nextChange - now, 2 ** 31 - 1));
  }
}

async function loadRanking(id, path, label, emptyMessage) {
  const list = byId(id);
  list.replaceChildren(make("li", "Loading…"));
  try {
    const { data } = await request(path);
    const rows = data.map((event) => {
      const row = make("li");
      row.append(eventButton(event, event.title + " · " + label(event)));
      return row;
    });
    list.replaceChildren(...(rows.length ? rows : [make("li", emptyMessage)]));
  } catch (error) {
    list.replaceChildren(make("li", error.message));
  }
}

function loadTrending() {
  return Promise.all([
    loadRanking("view-rankings", "/trending", (event) => event.score + (event.score === 1 ? " view" : " views"),
      "No views yet."),
    loadRanking("booking-rankings", "/trending/bookings", (event) => event.tickets_booked
      + (event.tickets_booked === 1 ? " ticket booked" : " tickets booked"), "No bookings yet."),
  ]);
}

function savePaymentDraft(draft) {
  paymentDraft = draft;
  if (draft) sessionStorage.setItem("ticketing_payment", JSON.stringify(draft));
  else sessionStorage.removeItem("ticketing_payment");
}

function showPayment() {
  const draft = paymentDraft;
  byId("payment-summary").textContent = draft.eventTitle + " · " + draft.ticketName + " × " + draft.quantity;
  byId("payment-total").textContent = prices(draft.total);
  byId("payment").querySelector("h1").focus();
}

async function loadReceipt(orderId) {
  const panel = byId("receipt-panel");
  const heading = byId("receipt").querySelector("h1");
  panel.hidden = true;
  heading.textContent = "Receipt";
  const { data: order } = await request("/orders/" + orderId);
  if (location.hash !== "#/receipt/" + orderId) return;
  heading.textContent = "Order confirmed";
  byId("receipt-order").textContent = "Order #" + order.id;
  byId("receipt-date").textContent = date(order.created_at);
  byId("receipt-total").textContent = prices(order.total_cents);
  byId("receipt-email").textContent = "Registered email: " + user.email;
  byId("receipt-reference").hidden = !order.payment_reference;
  byId("receipt-reference").textContent = order.payment_reference
    ? "Simulated payment reference " + order.payment_reference : "";
  byId("receipt-items").replaceChildren(...order.items.map((item) => {
    const row = make("li");
    row.append(make("strong", item.event_title),
      make("span", date(item.starts_at) + " · " + item.venue),
      make("span", item.quantity + " × " + item.ticket_type + " · " + prices(item.unit_price_cents) + " each"));
    return row;
  }));
  for (const id of ["save-ticket", "email-ticket"]) byId(id).dataset.orderId = order.id;
  panel.hidden = false;
  heading.focus();
}

async function loadOrders() {
  const { data } = await request("/users/me/orders");
  const panels = data.map((order) => {
    const panel = make("article", undefined, "panel order");
    const list = make("ul");
    for (const item of order.items) {
      list.append(make("li", item.event_title + " · " + item.ticket_type
        + " · " + item.quantity + " × " + prices(item.unit_price_cents)));
    }
    panel.append(make("h2", "Order " + order.id),
      make("p", [date(order.created_at), order.status, prices(order.total_cents)].join(" · ")), list);
    if (order.status === "paid") {
      const receipt = make("button", "View receipt");
      receipt.addEventListener("click", () => navigate("receipt", order.id));
      panel.append(receipt);
    }
    return panel;
  });
  byId("orders").replaceChildren(...(panels.length ? panels : [make("p", "No orders yet.")]));
}

function renderTable(id, headers, rows) {
  const target = byId(id);
  target.classList.add("table-scroll");
  if (!rows.length) {
    target.replaceChildren(make("p", "No records to display."));
    return;
  }
  const table = make("table");
  const heading = table.createTHead().insertRow();
  for (const text of headers) {
    const th = make("th", text);
    th.scope = "col";
    heading.append(th);
  }
  const body = table.createTBody();
  for (const values of rows) {
    const row = body.insertRow();
    for (const value of values) row.insertCell().textContent = value;
  }
  target.replaceChildren(table);
}

function localDateInput(value) {
  if (!value) return "";
  const current = new Date(value);
  return new Date(current.getTime() - current.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
}

function fillTicket() {
  const fields = byId("ticket-editor").elements;
  const ticket = tickets.find((item) => String(item.id) === fields.ticket_id.value);
  for (const name of ["name", "price_cents", "capacity"]) fields[name].value = ticket?.[name] ?? "";
}

async function chooseAdminEvent() {
  const fields = byId("event-editor").elements;
  const event = events.find((item) => String(item.id) === fields.event_id.value);
  fields.title.value = event?.title || "";
  fields.category.value = event?.category || "";
  if (event) fields.venue_id.value = event.venue.id;
  for (const name of eventDateFields) {
    fields[name].value = localDateInput(event?.[name]);
    fields[name].defaultValue = fields[name].value;
  }
  fields.status.value = event?.status || "draft";
  const ticketForm = byId("ticket-editor");
  ticketForm.querySelector("fieldset").disabled = !event;
  byId("ticket-context").textContent = event?.title || "Select an existing event.";
  tickets = event ? (await request("/admin/events/" + event.id + "/inventory")).data : [];
  ticketForm.elements.ticket_id.replaceChildren(option("New ticket type", ""),
    ...tickets.map((ticket) => option(ticket.name, ticket.id)));
  fillTicket();
  renderTable("admin-inventory", ["Ticket type", "Capacity", "Sold", "Remaining"],
    tickets.map((ticket) => [ticket.name, ticket.capacity, ticket.sold_count, ticket.remaining]));
}

async function loadAdmin(selected = "") {
  const [catalog, venues, activity] = await Promise.all([
    request("/admin/events"), request("/admin/venues"), request("/admin/activity"),
  ]);
  events = catalog.data;
  const fields = byId("event-editor").elements;
  fields.event_id.replaceChildren(option("New event", ""),
    ...events.map((event) => option(event.title + " · " + event.status, event.id)));
  fields.event_id.value = selected;
  showVenueOptions(venues.data, fields.venue_id.value);
  renderTable("admin-sales", ["Event", "Tickets sold", "Orders", "Revenue", "Reviews"],
    activity.data.events.map((event) => [event.title, event.tickets_sold, event.orders,
      prices(event.revenue_cents), event.reviews]));
  renderTable("admin-views", ["Event", "Views"],
    activity.data.top_by_views.map((event) => [event.title, event.score]));
  await chooseAdminEvent();
}

function showVenueOptions(venues, selected) {
  const selector = byId("event-editor").elements.venue_id;
  selector.replaceChildren(...venues.map((venue) => option(venue.name + " · " + venue.city, venue.id)));
  if (venues.some((venue) => String(venue.id) === String(selected))) selector.value = selected;
}

async function navigate(view, id, { replace = false } = {}) {
  const fragment = view === "catalog" ? "" : "#/" + view + (id === undefined ? "" : "/" + id);
  if (location.hash !== fragment) {
    history[replace ? "replaceState" : "pushState"](null, "", location.pathname + location.search + fragment);
  }
  tell();
  clearTimeout(registrationTimer);
  if (view !== "catalog") catalogController?.abort();
  setView(view);
  window.scrollTo(0, 0);
  try {
    if (view === "catalog") await loadCatalog();
    if (view === "detail") {
      activeEventId = id;
      byId("detail-title").textContent = "Loading event…";
      byId("detail-meta").textContent = "";
      byId("registration-window").textContent = "";
      for (const target of ["detail-content", "detail-tickets", "detail-reviews"]) byId(target).replaceChildren();
      for (const form of ["checkout", "checkout-sign-in", "checkout-availability", "review"]) byId(form).hidden = true;
      await loadDetail(id);
    }
    if (view === "payment") {
      if (!paymentDraft || paymentDraft.userId !== user?.id) {
        await navigate("catalog", undefined, { replace: true });
        tell("Choose tickets to continue to payment.");
        return;
      }
      showPayment();
    }
    if (view === "receipt") {
      if (!user) {
        await navigate("account", undefined, { replace: true });
        tell("Sign in to view your receipt.");
        return;
      }
      await loadReceipt(id);
    }
    if (view === "trending") await loadTrending();
    if (view === "history") await loadOrders();
    if (view === "admin") await loadAdmin();
  } catch (error) {
    tell(error.message, true);
  }
}

function showLocation() {
  const [view, id] = location.hash.slice(2).split("/");
  if (["detail", "receipt"].includes(view) && /^\d+$/.test(id) && Number.isSafeInteger(Number(id))) {
    return navigate(view, Number(id), { replace: true });
  }
  if (["payment", "trending", "account", "history", "admin"].includes(view)) return navigate(view);
  return navigate("catalog", undefined, { replace: true });
}

async function signIn(credentials) {
  const { data } = await post("/auth/login", credentials);
  token = data.access_token;
  sessionStorage.setItem("ticketing_token", token);
  user = (await request("/users/me")).data;
  updateNavigation();
  await navigate("catalog");
}

document.querySelectorAll("[data-view]").forEach((button) => {
  button.addEventListener("click", () => navigate(button.dataset.view));
});
byId("event-editor").elements.event_id.addEventListener("change", () => {
  chooseAdminEvent().catch((error) => tell(error.message, true));
});
byId("ticket-editor").elements.ticket_id.addEventListener("change", fillTicket);

byId("sign-out").addEventListener("click", () => {
  token = undefined;
  user = undefined;
  sessionStorage.removeItem("ticketing_token");
  savePaymentDraft(undefined);
  updateNavigation();
  navigate("catalog");
});

const search = byId("search");
function updateCatalog() {
  tell();
  loadCatalog().catch((error) => tell(error.message, true));
}
search.elements.q.addEventListener("input", updateCatalog);
search.elements.category.addEventListener("change", updateCatalog);
search.addEventListener("submit", (event) => event.preventDefault());
wireForm("login", async (form) => {
  await signIn(formValues(form));
  form.reset();
});
wireForm("register", async (form) => {
  const details = formValues(form);
  await post("/users", details);
  await signIn({ email: details.email, password: details.password });
  form.reset();
});
wireForm("checkout", async (form) => {
  const item = formValues(form);
  const ticket = activeEvent.ticket_types.find((candidate) => String(candidate.id) === item.ticket_type_id);
  const quantity = Number(item.quantity);
  if (!ticket || quantity > ticket.remaining) throw new Error("Choose an available quantity.");
  savePaymentDraft({ eventId: activeEvent.id, eventTitle: activeEvent.title, ticketId: ticket.id,
    ticketName: ticket.name, quantity, total: ticket.price_cents * quantity, userId: user.id,
    checkoutKey: crypto.randomUUID() });
  await navigate("payment");
});
byId("payment-back").addEventListener("click", () => {
  if (paymentDraft) navigate("detail", paymentDraft.eventId, { replace: true });
});
wireForm("confirm-payment", async () => {
  const draft = paymentDraft;
  if (!draft || draft.userId !== user?.id) throw new Error("Choose tickets to continue to payment.");
  const { data } = await post("/orders", { items: [{ ticket_type_id: draft.ticketId, quantity: draft.quantity }],
    expected_total_cents: draft.total, checkout_key: draft.checkoutKey });
  if (paymentDraft === draft) savePaymentDraft(undefined);
  if (draft.userId === user?.id) await navigate("receipt", data.id, { replace: true });
});
for (const id of ["save-ticket", "email-ticket"]) {
  byId(id).addEventListener("click", async (event) => {
    const button = event.currentTarget;
    const { orderId } = button.dataset;
    button.disabled = true;
    tell();
    try {
      const path = "/orders/" + orderId;
      if (id === "email-ticket") {
        const { data } = await request(path + "/email", { method: "POST" });
        tell("Ticket emailed to " + data.email + ".");
      } else {
        const { data } = await request(path + "/ticket.pdf", {}, "blob");
        const url = URL.createObjectURL(data);
        const link = make("a");
        link.href = url;
        link.download = "event-tickets-" + orderId + ".pdf";
        document.body.append(link);
        link.click();
        link.remove();
        setTimeout(() => URL.revokeObjectURL(url), 30_000);
      }
    } catch (error) {
      tell(error.message, true);
    } finally {
      button.disabled = false;
    }
  });
}
wireForm("review", async (form) => {
  const eventId = activeEvent.id;
  const review = formValues(form);
  await post("/events/" + eventId + "/reviews", { ...review, rating: Number(review.rating) });
  form.reset();
  try {
    if (activeEventId === eventId && !byId("detail").hidden) await loadDetail(eventId);
    tell("Review submitted.");
  } catch {
    tell("Review submitted. The updated review list could not be loaded.");
  }
});
wireForm("event-editor", async (form) => {
  const { event_id, ...values } = formValues(form);
  const body = { ...values, venue_id: Number(values.venue_id) };
  for (const name of eventDateFields) {
    if (event_id && values[name] === form.elements[name].defaultValue) delete body[name];
    else body[name] = new Date(values[name]).toISOString();
  }
  const { data } = await post(event_id ? "/admin/events/" + event_id : "/admin/events",
    body, event_id ? "PATCH" : "POST");
  await loadAdmin(String(data.id));
  tell("Event saved.");
});
wireForm("venue-editor", async (form) => {
  const values = formValues(form);
  const { data: venue } = await post("/admin/venues", { ...values, capacity: Number(values.capacity) });
  form.reset();
  const fields = byId("event-editor").elements;
  const label = venue.name + " · " + venue.city;
  fields.venue_id.add(option(label, venue.id));
  if (!fields.event_id.value) fields.venue_id.value = venue.id;
  tell("Venue created.");
});
wireForm("ticket-editor", async (form) => {
  const { ticket_id, name, price_cents, capacity } = formValues(form);
  const eventId = byId("event-editor").elements.event_id.value;
  await post(ticket_id ? "/admin/ticket-types/" + ticket_id : "/admin/events/" + eventId + "/ticket-types",
    { name, price_cents: Number(price_cents), capacity: Number(capacity) }, ticket_id ? "PATCH" : "POST");
  await chooseAdminEvent();
  tell("Ticket type saved.");
});

async function start() {
  if (token) {
    try {
      user = (await request("/users/me")).data;
    } catch {
      token = undefined;
      sessionStorage.removeItem("ticketing_token");
    }
  }
  try {
    const draft = JSON.parse(sessionStorage.getItem("ticketing_payment"));
    if (user && draft?.userId === user.id) paymentDraft = draft;
    else savePaymentDraft(undefined);
  } catch {
    savePaymentDraft(undefined);
  }
  updateNavigation();
  window.addEventListener("popstate", showLocation);
  await showLocation();
}
start();
