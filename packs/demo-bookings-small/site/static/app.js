// Aurelia Hotel Services: booking demo front end (vanilla JS, no external resources).
const $ = (s) => document.querySelector(s);
const state = { cfg: null, rooms: [], history: [], lang: (navigator.language || "en").slice(0, 2) };

const t = (room, key) => (room[`${key}_i18n`] && room[`${key}_i18n`][state.lang]) || room[key];

async function init() {
  state.cfg = await (await fetch("/api/config")).json();
  state.rooms = await (await fetch("/api/rooms")).json();
  const c = state.cfg;
  if (!c.languages.includes(state.lang)) state.lang = c.primary_language || "en";
  document.documentElement.lang = state.lang;
  const th = c.theme || {};
  const root = document.documentElement.style;
  if (th.primary) root.setProperty("--primary", th.primary);
  if (th.accent) root.setProperty("--accent", th.accent);
  if (th.background) root.setProperty("--bg", th.background);
  if (th.text) root.setProperty("--text", th.text);
  if (th.dark || c.features.includes("dark-mode")) document.documentElement.classList.add("dark");
  // Feature flags: hide anything the spec didn't ask for.
  document.querySelectorAll("[data-feature]").forEach((el) => {
    if (!c.features.includes(el.dataset.feature)) el.remove();
  });
  $("#brand").textContent = c.brand;
  $("#tagline").textContent = c.tagline;
  $("#hero-title").textContent = c.hero_title;
  $("#hero-subtitle").textContent = c.hero_subtitle;
  $("#footer-demo").textContent = `Demo · fictional company · generated for ${c.demo_id}`;
  $("#footer-prepared").textContent = `Prepared for ${c.prepared_for}`;
  document.title = `${c.brand}: booking demo`;
  renderRooms();
  if (c.features.includes("spa-upsell")) renderAddons(await (await fetch("/api/addons")).json());
  if (c.features.includes("dining-tips")) renderDining(await (await fetch("/api/restaurants")).json());
  const today = new Date(); const iso = (d) => d.toISOString().slice(0, 10);
  if ($("#ci")) { $("#ci").value = iso(new Date(today.getTime() + 7 * 864e5)); $("#co").value = iso(new Date(today.getTime() + 9 * 864e5)); }
  addMsg("bot", c.greeting);
  setupVoice();
}

function renderRooms(available) {
  const grid = $("#room-grid");
  grid.innerHTML = "";
  for (const r of state.rooms) {
    const el = document.createElement("article");
    el.className = "room" + (available ? (available.includes(r.id) ? " available" : " unavailable") : "");
    el.innerHTML = `<div class="art" aria-hidden="true">${r.emoji || "🛏️"}</div>
      <div class="body"><h3></h3><div class="meta"></div><p></p><div class="perks"></div><div class="price"></div></div>`;
    el.querySelector("h3").textContent = `${t(r, "name")} · ${r.id}`;
    el.querySelector(".meta").textContent = `${r.view} view · up to ${r.capacity} guests`;
    el.querySelector("p").textContent = t(r, "description") || "";
    el.querySelector(".price").textContent = `${r.price} ${state.cfg.currency} / night`;
    const perks = r.perks || [];
    el.querySelector(".perks").hidden = !perks.length;
    el.querySelector(".perks").textContent = perks.map((p) => `🎁 ${p}`).join("\n");
    grid.appendChild(el);
  }
}

function renderDining(list) {
  const grid = $("#dining-grid");
  if (!grid) return;
  if (!list.length) { grid.textContent = "Ask the assistant for today's recommendations."; return; }
  for (const r of list) {
    const el = document.createElement("article");
    el.className = "room addon";
    el.innerHTML = `<div class="art" aria-hidden="true">🍽️</div>
      <div class="body"><h3></h3><div class="meta"></div><div class="price"></div>
      <button class="btn btn-accent" type="button">Ask about it</button></div>`;
    el.querySelector("h3").textContent = r.name;
    el.querySelector(".meta").textContent = [r.cuisine, r.distance].filter(Boolean).join(" · ");
    el.querySelector(".price").textContent = [r.rating != null ? `⭐ ${r.rating}` : "", r.price ? `Price: ${r.price}` : ""].filter(Boolean).join(" · ");
    el.querySelector("button").addEventListener("click", () => {
      openChat();
      $("#chat-text").value = `Tell me about ${r.name}. Is it a good choice for dinner tonight?`;
    });
    grid.appendChild(el);
  }
}

function renderAddons(list) {
  const grid = $("#addon-grid");
  if (!grid) return;
  for (const a of list) {
    const el = document.createElement("article");
    el.className = "room addon";
    el.innerHTML = `<div class="art" aria-hidden="true"></div>
      <div class="body"><h3></h3><p></p><div class="price"></div>
      <button class="btn btn-accent" type="button">Add to my stay</button></div>`;
    el.querySelector(".art").textContent = a.emoji || "✨";
    el.querySelector("h3").textContent = t(a, "name");
    el.querySelector("p").textContent = t(a, "description") || "";
    el.querySelector(".price").textContent = `${a.price} ${state.cfg.currency} ${a.unit_label}`;
    el.querySelector("button").addEventListener("click", () => {
      openChat();
      $("#chat-text").value = `I'd like to add "${t(a, "name")}" to my stay.`;
    });
    grid.appendChild(el);
  }
}

const avail = $("#avail-form");
if (avail) avail.addEventListener("submit", async (e) => {
  e.preventDefault();
  const q = new URLSearchParams({ check_in: $("#ci").value, check_out: $("#co").value, guests: $("#guests").value });
  const res = await fetch(`/api/availability?${q}`);
  if (!res.ok) { $("#avail-result").textContent = "Please check the dates."; return; }
  const ids = await res.json();
  $("#avail-result").textContent = `${ids.length} of ${state.rooms.length} rooms available.`;
  renderRooms(ids);
  document.getElementById("rooms").scrollIntoView({ behavior: "smooth" });
});

// ---------------------------------------------------------------- chat
function openChat() { $("#chat").hidden = false; $("#chat-text").focus(); }
["#book-now", "#hero-book", "#bubble"].forEach((s) => $(s) && $(s).addEventListener("click", openChat));
$("#chat-close").addEventListener("click", () => ($("#chat").hidden = true));
const chipDining = $("#chip-dining");
if (chipDining) chipDining.addEventListener("click", () => {
  $("#chat-text").value = "Where should we eat tonight?";
  $("#chat-form").requestSubmit();
});

function addMsg(who, text, cls = "") {
  const el = document.createElement("div");
  el.className = `msg ${who} ${cls}`.trim();
  el.textContent = text;
  $("#chat-log").appendChild(el);
  $("#chat-log").scrollTop = 1e9;
  return el;
}

$("#chat-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const text = $("#chat-text").value.trim();
  if (!text) return;
  $("#chat-text").value = "";
  addMsg("me", text);
  state.history.push({ role: "user", content: text });
  const typing = addMsg("bot", "…", "typing");
  try {
    const res = await fetch("/api/chat", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ messages: state.history, lang: navigator.language || "en" }) });
    const data = await res.json();
    typing.remove();
    addMsg("bot", data.reply || "Sorry, something went wrong.");
    state.history.push({ role: "assistant", content: data.reply || "" });
    if (data.booking) {
      const b = data.booking;
      addMsg("bot", `✅ Booking ${b.ref}\n${b.room} (${b.room_id})\n${b.check_in} → ${b.check_out} · ${b.nights} night(s) · ${b.guests} guest(s)\nGuest: ${b.guest_name}${(b.addons || []).map((x) => `\n+ ${x.name}: ${x.amount} ${b.currency}`).join("")}\nTotal: ${b.total} ${b.currency} (demo, no payment)${(b.perks || []).length ? `\n🎁 Included: ${b.perks.join(", ")}` : ""}`, "booking");
    }
  } catch {
    typing.remove();
    addMsg("bot", "The assistant is unavailable right now. Please try again.");
  }
});

// ---------------------------------------------------------------- voice (browser speech-to-text)
function setupVoice() {
  const mic = $("#mic");
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!mic || !SR) return;
  mic.hidden = false;
  const rec = new SR();
  rec.interimResults = false;
  rec.lang = navigator.language || "en-US";
  rec.onresult = (ev) => { $("#chat-text").value = ev.results[0][0].transcript; $("#chat-form").requestSubmit(); };
  rec.onend = () => mic.classList.remove("listening");
  mic.addEventListener("click", () => { mic.classList.add("listening"); rec.start(); });
}

init();
