const state = {
  view: "deals",
  stores: [],
  seattle: { neighborhoods: [], presets: [] },
  dashboard: null,
  items: [],
  basket: null,
  adapters: null,
  filters: {
    search: "",
    category: "all",
    store: "all",
    sort_by: "deal_score",
    deals_only: false,
    favorites_only: false,
    in_store_only: false,
  },
  basketInStoreOnly: false,
};

async function api(path, options = {}) {
  const res = await fetch(path, options);
  if (!res.ok) {
    let msg = `Request failed (${res.status})`;
    try {
      const err = await res.json();
      msg = err.detail || err.message || msg;
    } catch (_) {}
    throw new Error(msg);
  }
  return res.json();
}

function esc(str) {
  return String(str ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function money(val) {
  if (val === null || val === undefined || Number.isNaN(Number(val))) return "—";
  return `$${Number(val).toFixed(2)}`;
}

let toastTimer = null;
function showToast(msg, isError = false) {
  const el = document.getElementById("toast");
  el.textContent = msg;
  el.classList.toggle("error", isError);
  el.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => {
    el.hidden = true;
  }, 3500);
}

function sourceLabel(src) {
  if (src === "seed") return { text: "Sample", cls: "badge-amber" };
  if (src === "kroger_api") return { text: "QFC Live", cls: "badge-green" };
  if (src === "serpapi_walmart") return { text: "Walmart Live", cls: "badge-green" };
  if (src === "serpapi_shopping") return { text: "Web Live", cls: "badge-green" };
  if (src === "url_import") return { text: "URL Live", cls: "badge-blue" };
  if (src === "csv_import") return { text: "CSV", cls: "badge-muted" };
  return { text: "Manual", cls: "badge-muted" };
}

function switchView(viewName) {
  state.view = viewName;
  document.querySelectorAll(".view").forEach((v) => v.classList.remove("active"));
  const target = document.getElementById(`view-${viewName}`);
  if (target) target.classList.add("active");

  document.querySelectorAll("[data-view]").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.view === viewName);
  });

  if (viewName === "catalog") loadCatalog();
  if (viewName === "basket") loadBasket();
  if (viewName === "deals") loadDashboard();
  if (viewName === "import") renderQuickTrackStoreInputs();
  if (viewName === "settings") loadAdaptersAndStores();
}

async function loadAllInitial() {
  await loadSeattleInfo();
  await Promise.all([loadStores(), loadDashboard(), loadBasket(), loadAdaptersStatus()]);
  renderQuickTrackStoreInputs();
}

async function loadSeattleInfo() {
  const info = await api("/api/seattle/info");
  state.seattle = info;
  const optionsHtml = (info.neighborhoods || [])
    .map((n) => `<option value="${esc(n.zip_code)}">${esc(n.zip_code)} &mdash; ${esc(n.name)}</option>`)
    .join("");
  document.getElementById("cfgZip").innerHTML = optionsHtml;
  document.getElementById("newStoreZip").innerHTML = optionsHtml;
}

async function loadStores() {
  const data = await api("/api/stores");
  state.stores = data.stores || [];
  renderStoreFilterPills();
  renderStoresManage();
}

async function loadDashboard() {
  const data = await api("/api/dashboard");
  state.dashboard = data;
  renderDashboard();
  populateCategorySelect(data.categories || []);
}

async function loadCatalog() {
  const p = new URLSearchParams();
  if (state.filters.search) p.set("search", state.filters.search);
  if (state.filters.category !== "all") p.set("category", state.filters.category);
  if (state.filters.store !== "all") p.set("store", state.filters.store);
  if (state.filters.deals_only) p.set("deals_only", "true");
  if (state.filters.favorites_only) p.set("favorites_only", "true");
  if (state.filters.in_store_only) p.set("in_store_only", "true");
  p.set("sort_by", state.filters.sort_by);

  const data = await api(`/api/items?${p.toString()}`);
  state.items = data.items || [];
  renderCatalog();
}

async function loadBasket() {
  const qs = state.basketInStoreOnly ? "?in_store_only=true" : "";
  const data = await api(`/api/shopping-list${qs}`);
  state.basket = data;
  document.getElementById("basketBadge").textContent = data.unchecked_count ?? data.item_count ?? 0;
  renderBasket();
}

async function loadAdaptersStatus() {
  const data = await api("/api/adapters/status");
  state.adapters = data;
  renderAdapterStatus();
}

async function loadAdaptersAndStores() {
  await Promise.all([loadStores(), loadAdaptersStatus()]);
}

function populateCategorySelect(categories) {
  const sel = document.getElementById("categoryFilter");
  const current = sel.value;
  sel.innerHTML = `<option value="all">All Categories</option>` +
    categories.map((c) => `<option value="${esc(c)}">${esc(c)}</option>`).join("");
  if (categories.includes(current)) sel.value = current;
}

function renderDashboard() {
  const d = state.dashboard;
  if (!d) return;

  const bannerEl = document.getElementById("dataSourceBanner");
  const krogerConfigured = (state.adapters?.adapters || []).find((a) => a.key === "kroger_api")?.configured;
  const liveCount = d.live_items_count ?? 0;
  const sampleCount = d.sample_only_items_count ?? d.total_items ?? 0;
  bannerEl.className = `source-banner ${liveCount > 0 && krogerConfigured ? "live" : ""}`;
  bannerEl.innerHTML = `
    <div>
      <strong>Price Feed Status:</strong>
      ${liveCount} live/custom item(s) &bull; ${sampleCount} sample starter item(s).
      ${krogerConfigured ? "QFC Live API is connected." : "Starter prices are sample data until you connect free QFC/Kroger API keys or log/extract real prices."}
    </div>
    <button class="btn btn-ghost btn-xs" type="button" data-jump="settings">
      ${krogerConfigured ? "API Settings" : "Connect Live QFC API"}
    </button>
  `;

  const kpiGrid = document.getElementById("kpiGrid");
  kpiGrid.innerHTML = `
    <div class="kpi-card">
      <div class="kpi-label">Tracked Products</div>
      <div class="kpi-value">${d.total_items}</div>
      <div class="kpi-sub">Across ${d.active_stores} active stores</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">Active Store Deals</div>
      <div class="kpi-value">${d.active_deals_count}</div>
      <div class="kpi-sub">${d.all_time_lows_count} at all-time low</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">Target Alerts Hit</div>
      <div class="kpi-value">${d.alerts_triggered_count}</div>
      <div class="kpi-sub">At or below your target price</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">Total Store Spread</div>
      <div class="kpi-value">${money(d.total_spread_potential)}</div>
      <div class="kpi-sub">Savings vs highest store prices</div>
    </div>
  `;

  const maxWins = Math.max(1, ...(d.store_wins || []).map((s) => s.wins));
  document.getElementById("storeWinsList").innerHTML = (d.store_wins || [])
    .map((s) => {
      const pct = Math.round((s.wins / maxWins) * 100);
      return `
        <div class="win-row">
          <div class="win-row-top">
            <span><span class="store-dot" style="display:inline-block;background:${esc(s.color)};margin-right:6px;"></span>${esc(s.name)}</span>
            <span>${s.wins} best prices</span>
          </div>
          <div class="bar-track">
            <div class="bar-fill" style="width:${pct}%;background:${esc(s.color)};"></div>
          </div>
        </div>
      `;
    })
    .join("");

  document.getElementById("alertsCountBadge").textContent = d.alerts?.length || 0;
  const alertsEl = document.getElementById("alertsList");
  if (!d.alerts?.length) {
    alertsEl.innerHTML = `<p class="muted text-sm">No target price alerts hit yet. Set a target price on any item!</p>`;
  } else {
    alertsEl.innerHTML = d.alerts
      .map((it) => `
        <div class="alert-row" data-open-item="${it.id}">
          <div>
            <strong>${esc(it.name)}</strong>
            <div class="text-xs muted">Target ${money(it.target_price)} &bull; Best at ${esc(it.best_listing?.store_name || "")}</div>
          </div>
          <span class="badge badge-green">${money(it.best_listing?.effective_price)}</span>
        </div>
      `)
      .join("");
  }

  document.getElementById("topDealsGrid").innerHTML = (d.top_deals || []).map(renderItemCard).join("");
}

function renderStoreFilterPills() {
  const activeStores = state.stores.filter((s) => s.is_active);
  const el = document.getElementById("storeFilterPills");
  el.innerHTML =
    `<button class="pill-btn ${state.filters.store === "all" ? "active" : ""}" data-store-filter="all">All Stores</button>` +
    activeStores
      .map(
        (s) =>
          `<button class="pill-btn ${state.filters.store === s.slug ? "active" : ""}" data-store-filter="${esc(s.slug)}">${esc(s.name)}</button>`
      )
      .join("");
}

function renderCatalog() {
  document.getElementById("catalogMeta").textContent = `Showing ${state.items.length} tracked item(s)`;
  const grid = document.getElementById("catalogGrid");
  if (!state.items.length) {
    grid.innerHTML = `<div class="panel"><p class="muted">No items matched your filters. Try clearing search or add a new item!</p></div>`;
    return;
  }
  grid.innerHTML = state.items.map(renderItemCard).join("");
}

function renderItemCard(item) {
  const badges = [];
  if (item.below_target) badges.push(`<span class="badge badge-green">Target Hit</span>`);
  if (item.is_all_time_low && item.deal_score >= 15) badges.push(`<span class="badge badge-amber">All-Time Low</span>`);
  if (item.spread_savings >= 0.5) badges.push(`<span class="badge badge-blue">Save ${money(item.spread_savings)}</span>`);

  const listingsHtml = (item.listings || [])
    .map((l) => {
      const regStrike = l.sale_price !== null && l.sale_price < l.regular_price
        ? `<span class="price-reg-strike">${money(l.regular_price)}</span>`
        : "";
      const promo = l.promo_label ? `<div class="promo-sub">${esc(l.promo_label)}</div>` : "";
      const discountChip = l.discount_pct >= 5 ? `<span class="badge badge-green">-${Math.round(l.discount_pct)}%</span>` : "";
      const deliveryChip = l.fulfillment_mode === "delivery" ? `<span class="badge badge-blue">Delivery</span>` : "";
      const src = sourceLabel(l.source);
      const srcChip = `<span class="badge ${src.cls}" title="Price source">${src.text}</span>`;
      const packDiff = l.listing_unit_size ? ` &bull; ${esc(l.effective_package_display)}` : "";
      const varNote = l.variant_note ? ` (${esc(l.variant_note)})` : "";
      return `
        <div class="store-price-row ${l.is_best_price ? "best" : ""}">
          <div class="store-name-tag">
            <span class="store-dot" style="background:${esc(l.store_color)}"></span>
            <div>
              <div><strong>${esc(l.store_name)}</strong> ${discountChip} ${deliveryChip} ${srcChip}</div>
              ${promo || varNote ? `<div class="promo-sub">${esc(l.promo_label)}${esc(varNote)}</div>` : ""}
            </div>
          </div>
          <div class="price-col">
            <div>${regStrike}<span class="price-eff">${money(l.effective_price)}</span></div>
            <div class="price-unit">${esc(l.unit_price_display)}${packDiff}</div>
          </div>
        </div>
      `;
    })
    .join("");

  const inList = item.shopping_list?.in_list;
  return `
    <article class="item-card">
      <div class="item-top">
        <div>
          <span class="badge badge-muted">${esc(item.category)}</span>
          ${item.variant_label ? `<span class="badge badge-blue">${esc(item.variant_label)}</span>` : ""}
          ${item.is_variable_weight ? `<span class="badge badge-amber">Variable Weight</span>` : ""}
          <h3 class="item-title" data-open-item="${item.id}">${esc(item.name)}</h3>
          <div class="item-meta">${esc(item.brand || "Generic")} &bull; ${item.unit_size} ${esc(item.unit_name)}${item.target_price ? ` &bull; Target ${money(item.target_price)}` : ""}</div>
        </div>
        <button class="fav-btn ${item.is_favorite ? "active" : ""}" data-fav-id="${item.id}" title="Toggle Favorite">${item.is_favorite ? "&#9733;" : "&#9734;"}</button>
      </div>
      ${badges.length ? `<div class="badge-row">${badges.join("")}</div>` : ""}
      <div class="store-rows">${listingsHtml || `<p class="muted text-xs">No store prices logged yet.</p>`}</div>
      <div class="card-actions">
        <button class="btn btn-ghost btn-xs" data-open-item="${item.id}">History &amp; Edit</button>
        <button class="btn ${inList ? "btn-secondary" : "btn-primary"} btn-xs" data-list-toggle="${item.id}" data-in-list="${inList ? "1" : "0"}">
          ${inList ? "In Basket" : "+ Add to Basket"}
        </button>
      </div>
    </article>
  `;
}

function renderBasket() {
  const b = state.basket;
  if (!b) return;

  const banner = document.getElementById("optimizerBanner");
  banner.innerHTML = `
    <h3>${esc(b.recommendation)}</h3>
    <p class="muted text-sm">
      Multi-store best total: <strong>${money(b.multi_store_plan?.total)}</strong>
      &bull; Regular baseline: ${money(b.multi_store_plan?.regular_baseline_total)}
      &bull; Total savings vs regular: <strong style="color:#34d399">${money(b.multi_store_plan?.savings_vs_regular)}</strong>
    </p>
  `;

  const singleEl = document.getElementById("singleStoreComparison");
  const opts = b.single_store_options || [];
  if (!opts.length || b.item_count === 0) {
    singleEl.innerHTML = `<p class="muted text-sm">Add items to compare single-store totals.</p>`;
  } else {
    const maxTotal = Math.max(1, ...opts.map((o) => o.total), b.multi_store_plan.total);
    singleEl.innerHTML =
      `<div class="win-row" style="margin-bottom:12px;">
        <div class="win-row-top"><span>Optimal Multi-Store Split</span><span style="color:#34d399">${money(b.multi_store_plan.total)}</span></div>
        <div class="bar-track"><div class="bar-fill" style="width:${Math.round((b.multi_store_plan.total / maxTotal) * 100)}%;background:#10b981;"></div></div>
      </div>` +
      opts
        .map((o) => {
          const pct = Math.round((o.total / maxTotal) * 100);
          const missingNote = o.complete_coverage ? "" : ` (missing ${o.total_items - o.covered_count})`;
          return `
            <div class="win-row" style="margin-bottom:10px;">
              <div class="win-row-top">
                <span>${esc(o.store_name)}${missingNote}</span>
                <span>${money(o.total)}</span>
              </div>
              <div class="bar-track"><div class="bar-fill" style="width:${pct}%;background:${esc(o.store_color)};"></div></div>
            </div>
          `;
        })
        .join("");
  }

  const planEl = document.getElementById("multiStorePlan");
  const planStores = b.multi_store_plan?.stores || [];
  if (!planStores.length) {
    planEl.innerHTML = `<p class="muted text-sm">No items in your pickup plan yet.</p>`;
  } else {
    planEl.innerHTML = planStores
      .map(
        (st) => `
          <div class="basket-store-card">
            <div class="basket-store-head">
              <span><span class="store-dot" style="display:inline-block;background:${esc(st.store_color)};margin-right:6px;"></span>${esc(st.store_name)}</span>
              <span>${money(st.subtotal)}</span>
            </div>
            ${st.items
              .map(
                (it) => `
                  <div class="basket-mini-item">
                    <span>${it.quantity}x ${esc(it.name)} ${it.promo_label ? `<em style="color:#fbbf24">(${esc(it.promo_label)})</em>` : ""}</span>
                    <span>${money(it.line_total)}</span>
                  </div>
                `
              )
              .join("")}
          </div>
        `
      )
      .join("");
  }

  const listEl = document.getElementById("shoppingListItems");
  if (!b.items?.length) {
    listEl.innerHTML = `<p class="muted text-sm">Your basket is empty. Add items from Better Deals or All Prices.</p>`;
  } else {
    listEl.innerHTML = b.items
      .map(
        (it) => `
          <div class="shopping-row ${it.list_checked ? "checked" : ""}">
            <div style="display:flex;align-items:center;gap:10px;">
              <input type="checkbox" ${it.list_checked ? "checked" : ""} data-list-check="${it.id}" />
              <div>
                <div class="shopping-name" style="font-weight:600;cursor:pointer;" data-open-item="${it.id}">${esc(it.name)}</div>
                <div class="text-xs muted">Best: ${esc(it.best_listing?.store_name || "—")} @ ${money(it.best_listing?.effective_price)}</div>
              </div>
            </div>
            <div class="qty-controls">
              <button class="btn btn-ghost btn-xs" data-list-qty="${it.id}" data-qty="${Math.max(1, it.list_quantity - 1)}">-</button>
              <span>${it.list_quantity}</span>
              <button class="btn btn-ghost btn-xs" data-list-qty="${it.id}" data-qty="${it.list_quantity + 1}">+</button>
              <button class="btn btn-danger btn-xs" data-list-remove="${it.id}">&times;</button>
            </div>
          </div>
        `
      )
      .join("");
  }
}

function renderQuickTrackStoreInputs() {
  const container = document.getElementById("qtStoreInputs");
  const active = state.stores.filter((s) => s.is_active);
  container.innerHTML = active
    .map(
      (s) => `
        <div class="store-input-box" data-qt-store="${s.id}" data-qt-slug="${esc(s.slug)}">
          <div class="store-input-title">
            <span class="store-dot" style="background:${esc(s.color)}"></span>
            <span>${esc(s.name)}</span>
          </div>
          <div class="form-row-3">
            <input type="number" step="0.01" min="0.01" placeholder="Regular $" class="qt-reg" />
            <input type="number" step="0.01" min="0.01" placeholder="Sale $ (opt)" class="qt-sale" />
            <input type="text" placeholder="Promo (e.g. Coupon)" class="qt-promo" />
          </div>
          <div class="form-row-3" style="margin-top:8px;">
            <input type="text" placeholder="Variant / pack note (opt)" class="qt-varnote" />
            <input type="number" step="0.01" min="0.01" placeholder="Store size (opt)" class="qt-size" />
            <input type="text" placeholder="Store unit (oz, ct, lb)" class="qt-unit" />
          </div>
        </div>
      `
    )
    .join("");
}

function renderStoresManage() {
  const listEl = document.getElementById("storesManageList");
  listEl.innerHTML = state.stores
    .map(
      (s) => {
        const modeBadge = s.fulfillment_mode === "delivery"
          ? `<span class="badge badge-blue">Delivery</span>`
          : `<span class="badge badge-green">In-Store</span>`;
        return `
        <div class="store-manage-row">
          <div>
            <strong><span class="store-dot" style="display:inline-block;background:${esc(s.color)};margin-right:6px;"></span>${esc(s.name)}</strong> ${modeBadge}
            <div class="text-xs muted">${esc(s.store_location_label || s.website_url)} &bull; ${esc(s.neighborhood || "Seattle")} (${esc(s.zip_code)})</div>
          </div>
          <button class="btn ${s.is_active ? "btn-secondary" : "btn-ghost"} btn-xs" data-toggle-store="${s.id}" data-active="${s.is_active ? "1" : "0"}">
            ${s.is_active ? "Active" : "Paused"}
          </button>
        </div>
      `;
      }
    )
    .join("");

  const existingNames = new Set(state.stores.map((s) => s.name.toLowerCase()));
  document.getElementById("presetStores").innerHTML = (state.seattle.presets || []).map((p) => {
    const added = existingNames.has(p.name.toLowerCase());
    return `<button class="pill-btn ${added ? "active" : ""}" data-add-preset="${esc(p.name)}" ${added ? "disabled" : ""}>${added ? "&#10003; " : "+ "}${esc(p.name)}</button>`;
  }).join("");
}

function renderAdapterStatus() {
  const d = state.adapters;
  if (!d) return;
  const s = d.settings || {};
  document.getElementById("sidebarZip").textContent = `Seattle • ${s.default_zip || "98101"}`;
  document.getElementById("cfgZip").value = s.default_zip || "98101";
  document.getElementById("cfgSeattleOnly").checked = s.seattle_only_mode !== false;
  document.getElementById("cfgChain").value = s.kroger_chain || "QFC";
  document.getElementById("cfgKrogerId").value = s.kroger_client_id || "";
  document.getElementById("cfgKrogerSecret").placeholder = s.has_kroger_secret
    ? "Saved (leave blank to keep)"
    : "Paste Kroger Client Secret";
  document.getElementById("cfgSerpApiKey").placeholder = s.has_serpapi_key
    ? "Saved (leave blank to keep)"
    : "Paste SerpAPI Key";

  const krogerAdapter = (d.adapters || []).find((a) => a.key === "kroger_api");
  const badge = document.getElementById("krogerStatusBadge");
  if (krogerAdapter?.configured) {
    badge.className = "badge badge-green";
    badge.textContent = "Live Connected";
  } else {
    badge.className = "badge badge-amber";
    badge.textContent = "Needs Free API Key";
  }

  const serpAdapter = (d.adapters || []).find((a) => a.key === "serpapi");
  const serpBadge = document.getElementById("serpStatusBadge");
  if (serpAdapter?.configured) {
    serpBadge.className = "badge badge-green";
    serpBadge.textContent = "Live Connected";
  } else {
    serpBadge.className = "badge badge-amber";
    serpBadge.textContent = "Needs API Key";
  }

  document.getElementById("adapterStatusList").innerHTML = (d.adapters || [])
    .map(
      (a) => `
        <div class="store-input-box">
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:4px;">
            <strong>${esc(a.name)}</strong>
            <span class="badge ${a.configured ? "badge-green" : "badge-amber"}">${esc(a.mode)}</span>
          </div>
          <p class="muted text-xs">${esc(a.description)}</p>
          ${a.setup_hint ? `<p class="text-xs" style="color:#93c5fd;margin:6px 0 0;">${esc(a.setup_hint)}</p>` : ""}
        </div>
      `
    )
    .join("");
}

function renderPriceHistorySvg(history) {
  if (!history || history.length < 2) {
    return `<p class="muted text-sm">Log more price updates over time to view multi-store trend lines.</p>`;
  }

  const w = 620;
  const h = 190;
  const padL = 44;
  const padR = 16;
  const padT = 16;
  const padB = 28;

  const prices = history.map((p) => Number(p.effective_price));
  const minP = Math.min(...prices) * 0.92;
  const maxP = Math.max(...prices) * 1.08;
  const spanP = Math.max(maxP - minP, 0.5);

  const times = history.map((p) => new Date(p.recorded_at).getTime());
  const minT = Math.min(...times);
  const maxT = Math.max(...times);
  const spanT = Math.max(maxT - minT, 1);

  const byStore = new Map();
  for (const pt of history) {
    if (!byStore.has(pt.store_slug)) {
      byStore.set(pt.store_slug, { name: pt.store_name, color: pt.store_color, points: [] });
    }
    byStore.get(pt.store_slug).points.push(pt);
  }

  const xOf = (t) => padL + ((t - minT) / spanT) * (w - padL - padR);
  const yOf = (p) => padT + (1 - (p - minP) / spanP) * (h - padT - padB);

  const gridLines = [0, 0.5, 1]
    .map((f) => {
      const val = minP + f * spanP;
      const y = yOf(val);
      return `
        <line x1="${padL}" y1="${y.toFixed(1)}" x2="${w - padR}" y2="${y.toFixed(1)}" stroke="#243452" stroke-dasharray="3 3" />
        <text x="${padL - 6}" y="${(y + 4).toFixed(1)}" text-anchor="end" fill="#94a3b8" font-size="10">$${val.toFixed(2)}</text>
      `;
    })
    .join("");

  const paths = [];
  const legend = [];
  for (const [, st] of byStore) {
    const pts = st.points
      .map((pt) => `${xOf(new Date(pt.recorded_at).getTime()).toFixed(1)},${yOf(Number(pt.effective_price)).toFixed(1)}`)
      .join(" ");
    const dots = st.points
      .map(
        (pt) =>
          `<circle cx="${xOf(new Date(pt.recorded_at).getTime()).toFixed(1)}" cy="${yOf(Number(pt.effective_price)).toFixed(1)}" r="3.5" fill="${esc(st.color)}" />`
      )
      .join("");
    paths.push(`<polyline fill="none" stroke="${esc(st.color)}" stroke-width="2.5" points="${pts}" />${dots}`);
    legend.push(`<span><span class="store-dot" style="display:inline-block;background:${esc(st.color)};margin-right:5px;"></span>${esc(st.name)}</span>`);
  }

  return `
    <svg viewBox="0 0 ${w} ${h}" style="width:100%;height:auto;display:block;">
      ${gridLines}
      ${paths.join("")}
    </svg>
    <div class="chart-legend">${legend.join("")}</div>
  `;
}

async function openItemModal(itemId) {
  const item = await api(`/api/items/${itemId}`);
  document.getElementById("modalCategory").textContent = item.category;
  document.getElementById("modalTitle").textContent = item.name;
  document.getElementById("modalSubtitle").textContent =
    `${item.brand || "Generic"}${item.variant_label ? ` • ${item.variant_label}` : ""} • ${item.unit_size} ${item.unit_name} • Low: ${money(item.history_stats?.min_price)} • Avg: ${money(item.history_stats?.avg_price)}`;

  const activeStores = state.stores.filter((s) => s.is_active);
  const storeOptions = activeStores.map((s) => `<option value="${s.id}">${esc(s.name)}</option>`).join("");
  const variantChips = (item.sibling_variants || []).length
    ? `<div class="variant-chips">
        <span class="pill-btn active">${esc(item.variant_label || item.name)}</span>
        ${item.sibling_variants
          .map((v) => `<button type="button" class="pill-btn" data-open-item="${v.id}">${esc(v.variant_label || v.name)} (${money(v.best_listing?.effective_price)})</button>`)
          .join("")}
      </div>`
    : "";

  document.getElementById("modalBody").innerHTML = `
    ${variantChips}
    <div class="chart-box">
      <div class="text-xs muted" style="margin-bottom:6px;">Price History Trend</div>
      ${renderPriceHistorySvg(item.price_history)}
    </div>

    <div class="store-rows" style="margin-bottom:16px;">
      ${(item.listings || [])
        .map(
          (l) => {
            const src = sourceLabel(l.source);
            return `
            <div class="store-price-row ${l.is_best_price ? "best" : ""}">
              <div class="store-name-tag">
                <span class="store-dot" style="background:${esc(l.store_color)}"></span>
                <div>
                  <strong>${esc(l.store_name)}</strong> <span class="badge ${src.cls}">${src.text}</span>
                  <div class="text-xs muted">${esc(l.promo_label || l.variant_note || "Regular shelf price")}${l.promo_min_qty > 1 ? ` &bull; Min qty ${l.promo_min_qty}` : ""}</div>
                </div>
              </div>
              <div class="price-col">
                <div>${l.sale_price ? `<span class="price-reg-strike">${money(l.regular_price)}</span>` : ""}<span class="price-eff">${money(l.effective_price)}</span></div>
                <div class="price-unit">${esc(l.unit_price_display)}${l.listing_unit_size ? ` &bull; ${esc(l.effective_package_display)}` : ""}</div>
              </div>
            </div>
          `;
          }
        )
        .join("")}
    </div>

    <div class="split-row">
      <form id="modalPriceForm" class="form-stack panel">
        <h3 style="margin:0;font-size:0.95rem;">Log / Update Store Price</h3>
        <label>Store
          <select id="mpStoreId">${storeOptions}</select>
        </label>
        <div class="form-row-2">
          <label>Regular Price ($) *
            <input type="number" step="0.01" min="0.01" id="mpReg" required />
          </label>
          <label>Sale / Deal Price ($)
            <input type="number" step="0.01" min="0.01" id="mpSale" placeholder="Optional" />
          </label>
        </div>
        <div class="form-row-3">
          <label>Promo Label
            <input type="text" id="mpPromo" placeholder="Digital Coupon..." />
          </label>
          <label>Promo Type
            <select id="mpPromoType">
              <option value="none">None</option>
              <option value="sale">Weekly Sale</option>
              <option value="digital_coupon">Digital Coupon</option>
              <option value="club_card">Club Card</option>
              <option value="rollback">Rollback</option>
              <option value="multi_buy">Multi-Buy</option>
              <option value="bogo">BOGO</option>
              <option value="clearance">Clearance</option>
            </select>
          </label>
          <label>Min Qty
            <input type="number" min="1" id="mpMinQty" value="1" />
          </label>
        </div>
        <div class="form-row-3">
          <label>Variant Note
            <input type="text" id="mpVarNote" placeholder="e.g. 3 lb bag" />
          </label>
          <label>Store Size
            <input type="number" step="0.01" min="0.01" id="mpSize" placeholder="Override" />
          </label>
          <label>Store Unit
            <input type="text" id="mpUnit" placeholder="oz, ct, lb" />
          </label>
        </div>
        <button type="submit" class="btn btn-primary btn-sm">Update Price</button>
      </form>

      <div class="form-stack panel">
        <h3 style="margin:0;font-size:0.95rem;">Alert &amp; Actions</h3>
        <form id="modalTargetForm" class="form-stack">
          <label>Target Alert Price ($)
            <input type="number" step="0.01" min="0.01" id="mtTarget" value="${item.target_price ?? ""}" placeholder="Notify when price drops &le;" />
          </label>
          <button type="submit" class="btn btn-secondary btn-sm">Save Target Price</button>
        </form>
        <div class="divider">Danger Zone</div>
        <button type="button" class="btn btn-danger btn-sm" id="modalDeleteBtn">Delete Tracked Item</button>
      </div>
    </div>
  `;

  const prefillModalPrice = () => {
    const sid = Number(document.getElementById("mpStoreId").value);
    const existing = (item.listings || []).find((l) => l.store_id === sid);
    document.getElementById("mpReg").value = existing ? existing.regular_price : "";
    document.getElementById("mpSale").value = existing?.sale_price ?? "";
    document.getElementById("mpPromo").value = existing?.promo_label ?? "";
    document.getElementById("mpPromoType").value = existing?.promo_type ?? "none";
    document.getElementById("mpMinQty").value = existing?.promo_min_qty ?? 1;
    document.getElementById("mpVarNote").value = existing?.variant_note ?? "";
    document.getElementById("mpSize").value = existing?.listing_unit_size ?? "";
    document.getElementById("mpUnit").value = existing?.listing_unit_name ?? "";
  };
  prefillModalPrice();
  document.getElementById("mpStoreId").onchange = prefillModalPrice;

  document.getElementById("modalPriceForm").onsubmit = async (e) => {
    e.preventDefault();
    try {
      const saleVal = document.getElementById("mpSale").value;
      const sizeVal = document.getElementById("mpSize").value;
      await api(`/api/items/${item.id}/prices`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          store_id: Number(document.getElementById("mpStoreId").value),
          regular_price: Number(document.getElementById("mpReg").value),
          sale_price: saleVal ? Number(saleVal) : null,
          promo_label: document.getElementById("mpPromo").value,
          promo_type: document.getElementById("mpPromoType").value,
          promo_min_qty: Number(document.getElementById("mpMinQty").value || 1),
          variant_note: document.getElementById("mpVarNote").value.trim(),
          listing_unit_size: sizeVal ? Number(sizeVal) : null,
          listing_unit_name: document.getElementById("mpUnit").value.trim(),
          source: "manual",
        }),
      });
      showToast("Price updated and recorded in history");
      await openItemModal(item.id);
      await refreshVisibleData();
    } catch (err) {
      showToast(err.message, true);
    }
  };

  document.getElementById("modalTargetForm").onsubmit = async (e) => {
    e.preventDefault();
    try {
      const tVal = document.getElementById("mtTarget").value;
      await api(`/api/items/${item.id}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ target_price: tVal ? Number(tVal) : null }),
      });
      showToast("Target price alert updated");
      await openItemModal(item.id);
      await refreshVisibleData();
    } catch (err) {
      showToast(err.message, true);
    }
  };

  document.getElementById("modalDeleteBtn").onclick = async () => {
    try {
      await api(`/api/items/${item.id}`, { method: "DELETE" });
      document.getElementById("itemModal").hidden = true;
      showToast("Item deleted");
      await refreshVisibleData();
    } catch (err) {
      showToast(err.message, true);
    }
  };

  document.getElementById("itemModal").hidden = false;
}

async function refreshVisibleData() {
  await Promise.all([loadDashboard(), loadBasket(), state.view === "catalog" ? loadCatalog() : Promise.resolve()]);
}

function bindEvents() {
  document.querySelectorAll("[data-view]").forEach((btn) => {
    btn.addEventListener("click", () => switchView(btn.dataset.view));
  });

  document.querySelectorAll("[data-jump]").forEach((btn) => {
    btn.addEventListener("click", () => switchView(btn.dataset.jump));
  });

  document.getElementById("quickAddTopBtn").addEventListener("click", () => switchView("import"));
  document.getElementById("syncLiveBtn").addEventListener("click", async () => {
    const btn = document.getElementById("syncLiveBtn");
    btn.disabled = true;
    btn.textContent = "Syncing...";
    try {
      const res = await api("/api/adapters/sync", { method: "POST" });
      await refreshVisibleData();
      showToast(res.message, !res.kroger_configured && res.updated_count === 0);
    } catch (err) {
      showToast(err.message, true);
    } finally {
      btn.disabled = false;
      btn.textContent = "Sync Live Prices";
    }
  });
  document.getElementById("refreshAllBtn").addEventListener("click", async () => {
    await refreshVisibleData();
    showToast("Refreshed deals & prices");
  });

  let searchTimer = null;
  document.getElementById("globalSearch").addEventListener("input", (e) => {
    state.filters.search = e.target.value;
    clearTimeout(searchTimer);
    searchTimer = setTimeout(() => {
      if (state.view !== "catalog" && state.filters.search.trim().length > 0) {
        switchView("catalog");
      } else {
        loadCatalog();
      }
    }, 220);
  });

  document.getElementById("categoryFilter").addEventListener("change", (e) => {
    state.filters.category = e.target.value;
    loadCatalog();
  });

  document.getElementById("sortFilter").addEventListener("change", (e) => {
    state.filters.sort_by = e.target.value;
    loadCatalog();
  });

  document.getElementById("dealsOnlyToggle").addEventListener("change", (e) => {
    state.filters.deals_only = e.target.checked;
    loadCatalog();
  });

  document.getElementById("favoritesOnlyToggle").addEventListener("change", (e) => {
    state.filters.favorites_only = e.target.checked;
    loadCatalog();
  });

  document.getElementById("catalogInStoreToggle").addEventListener("change", (e) => {
    state.filters.in_store_only = e.target.checked;
    loadCatalog();
  });

  document.getElementById("basketInStoreToggle").addEventListener("change", (e) => {
    state.basketInStoreOnly = e.target.checked;
    loadBasket();
  });

  document.getElementById("closeModalBtn").addEventListener("click", () => {
    document.getElementById("itemModal").hidden = true;
  });

  document.getElementById("itemModal").addEventListener("click", (e) => {
    if (e.target.id === "itemModal") document.getElementById("itemModal").hidden = true;
  });

  // Delegated click handlers
  document.body.addEventListener("click", async (e) => {
    const storePill = e.target.closest("[data-store-filter]");
    if (storePill) {
      state.filters.store = storePill.dataset.storeFilter;
      renderStoreFilterPills();
      loadCatalog();
      return;
    }

    const openEl = e.target.closest("[data-open-item]");
    if (openEl) {
      openItemModal(Number(openEl.dataset.openItem));
      return;
    }

    const favEl = e.target.closest("[data-fav-id]");
    if (favEl) {
      const id = Number(favEl.dataset.favId);
      const isFav = favEl.classList.contains("active");
      await api(`/api/items/${id}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ is_favorite: !isFav }),
      });
      await refreshVisibleData();
      return;
    }

    const listToggle = e.target.closest("[data-list-toggle]");
    if (listToggle) {
      const id = Number(listToggle.dataset.listToggle);
      const inList = listToggle.dataset.inList === "1";
      if (inList) {
        await api(`/api/shopping-list/${id}`, { method: "DELETE" });
        showToast("Removed from Smart Basket");
      } else {
        await api("/api/shopping-list", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ item_id: id, quantity: 1 }),
        });
        showToast("Added to Smart Basket");
      }
      await refreshVisibleData();
      return;
    }

    const qtyBtn = e.target.closest("[data-list-qty]");
    if (qtyBtn) {
      await api(`/api/shopping-list/${qtyBtn.dataset.listQty}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ quantity: Number(qtyBtn.dataset.qty) }),
      });
      await loadBasket();
      return;
    }

    const remBtn = e.target.closest("[data-list-remove]");
    if (remBtn) {
      await api(`/api/shopping-list/${remBtn.dataset.listRemove}`, { method: "DELETE" });
      await loadBasket();
      return;
    }

    const toggleStoreBtn = e.target.closest("[data-toggle-store]");
    if (toggleStoreBtn) {
      const sid = Number(toggleStoreBtn.dataset.toggleStore);
      const active = toggleStoreBtn.dataset.active === "1";
      await api(`/api/stores/${sid}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ is_active: !active }),
      });
      await loadStores();
      renderQuickTrackStoreInputs();
      await refreshVisibleData();
      showToast("Store updated");
      return;
    }

    const presetBtn = e.target.closest("[data-add-preset]");
    if (presetBtn) {
      const preset = (state.seattle.presets || []).find((p) => p.name === presetBtn.dataset.addPreset);
      if (!preset) return;
      try {
        await api("/api/stores", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(preset),
        });
        await loadStores();
        renderQuickTrackStoreInputs();
        showToast(`Added ${preset.name} (Seattle)`);
      } catch (err) {
        showToast(err.message);
      }
      return;
    }

    const krogerImportBtn = e.target.closest("[data-import-kroger-idx]");
    if (krogerImportBtn && window._lastKrogerProducts) {
      const p = window._lastKrogerProducts[Number(krogerImportBtn.dataset.importKrogerIdx)];
      const qfcStore = state.stores.find((s) => s.slug === "qfc") || state.stores[0];
      if (!p || !qfcStore) return;
      await api("/api/items/quick", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          item: {
            name: p.name,
            brand: p.brand || "",
            category: "Groceries",
            upc: p.upc || "",
            unit_size: p.unit_size || 1,
            unit_name: p.unit_name || "ea",
            image_url: p.image_url || "",
          },
          prices: [
            {
              store_id: qfcStore.id,
              regular_price: p.regular_price,
              sale_price: p.sale_price,
              promo_label: p.promo_label || "",
              promo_type: p.sale_price ? "sale" : "none",
              product_url: p.product_url || "",
              external_product_id: p.external_id || "",
              in_stock: p.in_stock,
              source: "kroger_api",
            },
          ],
        }),
      });
      showToast(`Tracked ${p.name} in ${qfcStore.name}`);
      await refreshVisibleData();
      return;
    }

    const serpImportBtn = e.target.closest("[data-import-serp-idx]");
    if (serpImportBtn && window._lastSerpProducts) {
      const p = window._lastSerpProducts[Number(serpImportBtn.dataset.importSerpIdx)];
      if (!p) return;
      const storeHint = (p.store_name || "Walmart").toLowerCase();
      let targetStore = state.stores.find((s) => storeHint.includes(s.name.toLowerCase()));
      if (!targetStore) {
        targetStore = state.stores.find((s) => s.slug === "walmart") || state.stores[0];
      }
      if (!targetStore) return;
      await api("/api/items/quick", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          item: {
            name: p.name,
            brand: p.brand || "",
            category: "Groceries",
            unit_size: p.unit_size || 1,
            unit_name: p.unit_name || "ea",
            image_url: p.image_url || "",
          },
          prices: [
            {
              store_id: targetStore.id,
              regular_price: p.regular_price,
              sale_price: p.sale_price,
              promo_label: p.promo_label || "",
              promo_type: p.sale_price ? "rollback" : "none",
              product_url: p.product_url || "",
              external_product_id: p.external_id || "",
              in_stock: p.in_stock ?? true,
              source: p.raw_source || "serpapi_walmart",
            },
          ],
        }),
      });
      showToast(`Tracked ${p.name} in ${targetStore.name}`);
      await refreshVisibleData();
    }
  });

  document.body.addEventListener("change", async (e) => {
    const chk = e.target.closest("[data-list-check]");
    if (chk) {
      await api(`/api/shopping-list/${chk.dataset.listCheck}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ checked: chk.checked }),
      });
      await loadBasket();
    }
  });

  // Quick Track Form
  document.getElementById("quickTrackForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const prices = [];
      const productUrl = document.getElementById("qtUrl").value.trim();
      document.querySelectorAll("[data-qt-store]").forEach((box) => {
        const reg = box.querySelector(".qt-reg").value;
        if (!reg) return;
        const sale = box.querySelector(".qt-sale").value;
        const promo = box.querySelector(".qt-promo").value.trim();
        const varNote = box.querySelector(".qt-varnote").value.trim();
        const storeSize = box.querySelector(".qt-size").value;
        const storeUnit = box.querySelector(".qt-unit").value.trim();
        prices.push({
          store_id: Number(box.dataset.qtStore),
          regular_price: Number(reg),
          sale_price: sale ? Number(sale) : null,
          promo_label: promo,
          promo_type: sale ? "sale" : "none",
          variant_note: varNote,
          listing_unit_size: storeSize ? Number(storeSize) : null,
          listing_unit_name: storeUnit,
          product_url: productUrl,
          source: "manual",
        });
      });

      const targetVal = document.getElementById("qtTarget").value;
      await api("/api/items/quick", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          item: {
            name: document.getElementById("qtName").value.trim(),
            brand: document.getElementById("qtBrand").value.trim(),
            variant_label: document.getElementById("qtVariant").value.trim(),
            product_group: document.getElementById("qtGroup").value.trim(),
            category: document.getElementById("qtCategory").value,
            unit_size: Number(document.getElementById("qtUnitSize").value || 1),
            unit_name: document.getElementById("qtUnitName").value,
            is_variable_weight: document.getElementById("qtVariableWeight").checked,
            target_price: targetVal ? Number(targetVal) : null,
          },
          prices,
        }),
      });

      e.target.reset();
      document.getElementById("qtUnitSize").value = "1";
      showToast("Item tracked!");
      await refreshVisibleData();
      switchView("catalog");
    } catch (err) {
      showToast(err.message, true);
    }
  });

  // URL Extractor
  document.getElementById("extractUrlBtn").addEventListener("click", async () => {
    const url = document.getElementById("extractUrlInput").value.trim();
    if (!url) return;
    const out = document.getElementById("extractUrlResult");
    out.innerHTML = `<span class="muted text-sm">Extracting metadata...</span>`;
    try {
      const res = await api("/api/adapters/extract-url", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ url }),
      });
      if (res.blocked || res.error) {
        out.innerHTML = `<div class="badge badge-amber">Notice</div><p class="text-xs muted mt-12">${esc(res.error)}</p>`;
        document.getElementById("qtUrl").value = url;
        return;
      }
      if (res.name) document.getElementById("qtName").value = res.name;
      if (res.brand) document.getElementById("qtBrand").value = res.brand;
      document.getElementById("qtUrl").value = res.url || url;
      out.innerHTML = `
        <div class="badge badge-green">Extracted (${esc(res.extraction_method)})</div>
        <p class="text-sm" style="margin:6px 0 0;"><strong>${esc(res.name || "Untitled")}</strong> &mdash; ${res.price ? money(res.price) : "Price not detected"}</p>
      `;
      if (res.price) {
        const domain = (res.domain || "").toLowerCase();
        const boxes = Array.from(document.querySelectorAll("[data-qt-store]"));
        const matchedBox = boxes.find((b) => domain.includes((b.dataset.qtSlug || "").replace("-", ""))) || boxes[0];
        if (matchedBox) matchedBox.querySelector(".qt-reg").value = res.price;
      }
    } catch (err) {
      out.innerHTML = `<p class="text-xs" style="color:#fda4af;">${esc(err.message)}</p>`;
    }
  });

  // Live Kroger Search
  document.getElementById("krogerSearchBtn").addEventListener("click", async () => {
    const q = document.getElementById("krogerSearchInput").value.trim();
    if (q.length < 2) return;
    const out = document.getElementById("krogerSearchResults");
    out.innerHTML = `<span class="muted text-sm">Searching Kroger/QFC API...</span>`;
    try {
      const res = await api("/api/adapters/kroger/search", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ query: q }),
      });
      if (!res.configured) {
        out.innerHTML = `<p class="text-xs muted">${esc(res.message)}</p>`;
        return;
      }
      window._lastKrogerProducts = res.products || [];
      if (!window._lastKrogerProducts.length) {
        out.innerHTML = `<p class="text-xs muted">No products found for "${esc(q)}".</p>`;
        return;
      }
      out.innerHTML = window._lastKrogerProducts
        .map(
          (p, idx) => `
            <div class="kroger-result-card">
              <div>
                <strong>${esc(p.name)}</strong>
                <div class="text-xs muted">${esc(p.brand)} &bull; ${esc(p.size_text)} &bull; ${money(p.sale_price ?? p.regular_price)}</div>
              </div>
              <button class="btn btn-primary btn-xs" data-import-kroger-idx="${idx}">Track</button>
            </div>
          `
        )
        .join("");
    } catch (err) {
      out.innerHTML = `<p class="text-xs" style="color:#fda4af;">${esc(err.message)}</p>`;
    }
  });

  // Live SerpAPI Walmart / Seattle Search
  document.getElementById("serpSearchBtn").addEventListener("click", async () => {
    const q = document.getElementById("serpSearchInput").value.trim();
    if (q.length < 2) return;
    const engine = document.getElementById("serpEngineSelect").value;
    const out = document.getElementById("serpSearchResults");
    out.innerHTML = `<span class="muted text-sm">Searching live prices...</span>`;
    try {
      const res = await api("/api/adapters/serpapi/search", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ query: q, engine }),
      });
      if (!res.configured) {
        out.innerHTML = `<p class="text-xs muted">${esc(res.message)}</p>`;
        return;
      }
      window._lastSerpProducts = res.products || [];
      if (!window._lastSerpProducts.length) {
        out.innerHTML = `<p class="text-xs muted">No products found for "${esc(q)}".</p>`;
        return;
      }
      out.innerHTML = window._lastSerpProducts
        .map(
          (p, idx) => `
            <div class="kroger-result-card">
              <div>
                <strong>${esc(p.name)}</strong>
                <div class="text-xs muted">${esc(p.store_name || "Walmart")} &bull; ${money(p.sale_price ?? p.regular_price)} ${p.promo_label ? `&bull; ${esc(p.promo_label)}` : ""}</div>
              </div>
              <button class="btn btn-primary btn-xs" data-import-serp-idx="${idx}">Track</button>
            </div>
          `
        )
        .join("");
    } catch (err) {
      out.innerHTML = `<p class="text-xs" style="color:#fda4af;">${esc(err.message)}</p>`;
    }
  });

  // CSV Import
  document.getElementById("csvUploadInput").addEventListener("change", async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      const form = new FormData();
      form.append("file", file);
      const data = await api("/api/import/csv", { method: "POST", body: form });
      document.getElementById("csvImportStatus").innerHTML =
        `<p class="text-sm" style="color:#34d399;">Imported ${data.created_items} new item(s) and ${data.updated_prices} store price(s).</p>`;
      await refreshVisibleData();
    } catch (err) {
      showToast(err.message, true);
    } finally {
      e.target.value = "";
    }
  });

  // Add Custom Store
  document.getElementById("addStoreForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await api("/api/stores", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name: document.getElementById("newStoreName").value.trim(),
          store_location_label: document.getElementById("newStoreLabel").value.trim(),
          zip_code: document.getElementById("newStoreZip").value || "98101",
          fulfillment_mode: document.getElementById("newStoreFulfillment").value,
          color: document.getElementById("newStoreColor").value,
          adapter_type: "manual",
        }),
      });
      e.target.reset();
      await loadStores();
      renderQuickTrackStoreInputs();
      showToast("Seattle store added");
    } catch (err) {
      showToast(err.message);
    }
  });

  // Adapter Settings
  document.getElementById("adapterConfigForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await api("/api/adapters/config", {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          default_zip: document.getElementById("cfgZip").value,
          seattle_only_mode: document.getElementById("cfgSeattleOnly").checked,
          kroger_chain: document.getElementById("cfgChain").value,
          kroger_client_id: document.getElementById("cfgKrogerId").value.trim(),
          kroger_client_secret: document.getElementById("cfgKrogerSecret").value.trim(),
          serpapi_api_key: document.getElementById("cfgSerpApiKey").value.trim(),
        }),
      });
      document.getElementById("cfgKrogerSecret").value = "";
      document.getElementById("cfgSerpApiKey").value = "";
      await loadAdaptersStatus();
      await loadDashboard();
      showToast("Seattle settings saved locally");
    } catch (err) {
      showToast(err.message, true);
    }
  });
}

if ("serviceWorker" in navigator) {
  navigator.serviceWorker.register("/sw.js").catch(() => {});
}

bindEvents();
loadAllInitial().catch((err) => showToast(err.message));
