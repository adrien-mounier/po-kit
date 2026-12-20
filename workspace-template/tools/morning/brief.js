/* This view reads saved snapshots. Copy controls never mutate task status or replan. */
(() => {
  "use strict";
  const D = JSON.parse(document.getElementById("morning-data").textContent);
  const L = D.labels;
  document.documentElement.classList.add("js");
  const drawer = document.getElementById("task-drawer");
  const drawerBody = document.getElementById("drawer-content");
  const narrow = window.matchMedia("(max-width: 980px)");
  const requestDialog = document.getElementById("request-dialog");
  const feedback = document.getElementById("feedback");
  const readingPane = document.getElementById("reading-pane");
  const dayThread = document.getElementById("day-thread");
  const agendaLabels = new Map([...document.querySelectorAll("#day-thread .blk")].map(n => [n, n.getAttribute("aria-label")]));
  let selected = null;
  let activeTab = "today";
  let lastFeedback = D.feedback;
  let feedbackKey = "";
  let toastTimer;
  let pollTimer;
  let polling = false;
  let closingForResize = false;
  let panelMeasureFrame;
  const params = new URLSearchParams(location.search);

  function notify(message) {
    const toast = document.getElementById("toast");
    const drawerCopy = document.getElementById("drawer-copy-feedback");
    clearTimeout(toastTimer);
    toast.classList.remove("show");
    drawerCopy.classList.add("sr");
    const host = drawer.open ? drawerCopy : toast;
    host.textContent = message;
    if (host === drawerCopy) host.classList.remove("sr");
    else toast.classList.add("show");
    toastTimer = setTimeout(() => {
      toast.classList.remove("show");
      drawerCopy.classList.add("sr");
    }, 5500);
  }

  async function copyRequest(ask) {
    try {
      await navigator.clipboard.writeText(ask);
      notify(L.copy_ok);
    } catch (_) {
      document.getElementById("request-text").value = ask;
      document.getElementById("request-explanation").textContent = L.copy_failed;
      requestDialog.showModal();
      document.getElementById("request-text").focus();
      document.getElementById("request-text").select();
    }
  }

  function tab(name, focus = false) {
    if (!["today", "pending"].includes(name)) return;
    activeTab = name;
    for (const t of document.querySelectorAll(".tab")) {
      const on = t.id === "tab-" + name;
      t.setAttribute("aria-selected", String(on));
      t.tabIndex = on ? 0 : -1;
      document.getElementById(t.getAttribute("aria-controls")).classList.toggle("is-on", on);
      if (on && focus) t.focus();
    }
    measurePanel();
  }

  function detailNode(id) {
    return [...document.querySelectorAll("#reading-pane [data-detail]")].find(n => n.dataset.detail === id);
  }

  function agendaButton(id) {
    return [...document.querySelectorAll("#day-thread [data-select]")].find(n => n.dataset.select === id);
  }

  function populateDrawer() {
    const source = detailNode(selected);
    if (!source) return;
    const clone = source.cloneNode(true);
    const ids = new Map();
    for (const n of [clone, ...clone.querySelectorAll("[id]")]) {
      if (!n.id) continue;
      ids.set(n.id, "drawer-" + n.id);
      n.id = "drawer-" + n.id;
    }
    for (const n of [clone, ...clone.querySelectorAll("[aria-labelledby], [aria-controls], [aria-describedby]")]) {
      for (const attr of ["aria-labelledby", "aria-controls", "aria-describedby"]) {
        if (n.hasAttribute(attr)) n.setAttribute(attr, n.getAttribute(attr).split(" ").map(id => ids.get(id) || id).join(" "));
      }
    }
    clone.querySelector("h2").id = "drawer-title";
    clone.setAttribute("aria-labelledby", "drawer-title");
    drawerBody.replaceChildren(clone);
    drawerBody.scrollTop = 0;
    renderFeedback(lastFeedback, true);
  }

  function select(id, openDrawer = true) {
    const source = detailNode(id);
    if (!source) return;
    selected = id;
    for (const n of document.querySelectorAll("#reading-pane [data-detail]")) n.classList.toggle("is-on", n === source);
    for (const n of document.querySelectorAll("#day-thread [data-select]")) {
      const on = n.dataset.select === id;
      n.setAttribute("aria-pressed", String(on));
      n.closest(".stop").classList.toggle("is-sel", on);
    }
    document.getElementById("reading-pane").scrollTop = 0;
    measurePanel();
    if (narrow.matches && openDrawer) {
      const wasOpen = drawer.open;
      populateDrawer();
      if (!wasOpen) drawer.showModal();
      else drawer.querySelector("[data-close-drawer]").focus();
    }
  }

  drawer.addEventListener("close", () => {
    if (!closingForResize) agendaButton(selected)?.focus({preventScroll: true});
    closingForResize = false;
  });
  narrow.addEventListener("change", () => {
    if (!narrow.matches && drawer.open) {
      closingForResize = true;
      drawer.close();
      agendaButton(selected)?.focus({preventScroll: true});
    }
  });

  function time(value) {
    if (!value) return "";
    const at = new Date(value);
    if (Number.isNaN(at.getTime())) return "";
    const local = D.timezone ? at : new Date(at.getTime() + D.offset_minutes * 60000);
    return new Intl.DateTimeFormat(D.language, {hour: "2-digit", minute: "2-digit", hour12: false, timeZone: D.timezone || "UTC"}).format(local);
  }

  function svg(name) {
    const paths = {
      check: '<path d="m5 12 4 4L19 6"/>',
      warn: '<path d="M12 3 2 21h20L12 3ZM12 9v5M12 17h.01"/>',
      refresh: '<path d="M20 7v5h-5M4 17v-5h5M5 8a8 8 0 0 1 13-3l2 2M19 16a8 8 0 0 1-13 3l-2-2"/>'
    };
    const host = document.createElement("span");
    host.innerHTML = '<svg class="i" aria-hidden="true" viewBox="0 0 24 24">' + paths[name] + '</svg>';
    return host.firstElementChild;
  }

  function feedbackSpec(state) {
    let kind = state.phase;
    if (state.render_failed && (["ready", "unchanged", "view_failed"].includes(kind) ||
        (kind === "saved" && !state.saved_view_behind && state.view_id === D.view_id))) kind = "view_failed";
    if (!["failed", "verify", "saving", "offline"].includes(kind) &&
        (state.saved_view_behind || (state.view_id && state.view_id !== D.view_id))) {
      kind = state.phase === "saved" || state.saved_view_behind ? "stale" : "view_changed";
    }
    const result = {kind, tone: "saved", title: L[kind] || L.ready, detail: L[kind + "_detail"] || L.ready_detail, action: null};
    if (kind === "failed") Object.assign(result, {tone: "failed", action: "retry"});
    if (kind === "verify") Object.assign(result, {tone: "stale", action: "verify_action"});
    if (kind === "saving") result.tone = "saving";
    if (kind === "offline") Object.assign(result, {tone: "stale", action: "refresh"});
    if (kind === "view_failed") Object.assign(result, {tone: "stale", action: "refresh_agent"});
    if (kind === "view_changed") Object.assign(result, {tone: "stale", action: "refresh"});
    if (kind === "stale") Object.assign(result, {tone: "stale", action: state.render_failed || state.saved_view_behind ? "refresh_agent" : "refresh",
                                                  detail: state.render_failed ? L.render_failed : L.stale_detail});
    if (state.followup_failed && kind !== "failed" && kind !== "verify") {
      result.detail += " " + L.followup_failed;
      if (!result.action) result.action = "verify_action";
    }
    return result;
  }

  function feedbackRow(state, spec) {
    const row = document.createElement("div");
    row.className = "feedback-row";
    const copy = document.createElement("div");
    copy.className = "feedback-copy";
    copy.append(svg(spec.tone === "saved" ? "check" : spec.tone === "failed" ? "warn" : "refresh"));
    const body = document.createElement("div");
    const strong = document.createElement("strong");
    strong.textContent = spec.title;
    body.append(strong);
    const stamp = document.createElement("span");
    stamp.className = "timestamp";
    stamp.textContent = [state.saved_at ? L.saved + " " + time(state.saved_at) : state.operation_at ? L.attempted + " " + time(state.operation_at) : "", state.view_at ? L.generated + " " + time(state.view_at) : ""].filter(Boolean).join(" · ");
    body.append(stamp);
    const explanation = document.createElement("p");
    explanation.textContent = spec.detail;
    body.append(explanation);
    copy.append(body);
    row.append(copy);
    if (spec.action) {
      const actions = document.createElement("div");
      actions.className = "feedback-actions";
      const control = document.createElement("button");
      control.type = "button";
      control.className = "btn";
      control.dataset.recovery = spec.action;
      control.textContent = L[spec.action];
      actions.append(control);
      row.append(actions);
    }
    return row;
  }

  function renderFeedback(state, drawerOnly = false) {
    lastFeedback = state;
    const spec = feedbackSpec(state);
    const key = JSON.stringify([spec, state.saved_at, state.operation_at, state.view_at]);
    if (!drawerOnly && key !== feedbackKey) {
      feedbackKey = key;
      const host = document.getElementById("feedback");
      host.dataset.tone = spec.tone;
      const row = feedbackRow(state, spec);
      row.classList.add("wrap");
      host.replaceChildren(row);
      measureFeedback();
    }
    if (drawer.open || drawerOnly) {
      const host = document.getElementById("drawer-feedback");
      if (drawerOnly || host.dataset.feedbackKey !== key) {
        host.dataset.tone = spec.tone;
        host.dataset.feedbackKey = key;
        host.replaceChildren(feedbackRow(state, spec));
      }
    }
  }

  function measureFeedback() {
    const height = Math.ceil(feedback.getBoundingClientRect().height) + "px";
    if (document.documentElement.style.getPropertyValue("--feedback-height") !== height) {
      document.documentElement.style.setProperty("--feedback-height", height);
    }
    measurePanel();
  }

  function measurePanel() {
    if (narrow.matches || activeTab !== "today") return;
    const rem = parseFloat(getComputedStyle(document.documentElement).fontSize);
    const strip = Math.ceil(feedback.getBoundingClientRect().height);
    const rail = dayThread.getBoundingClientRect();
    // The rail is independent of the pane. A long detail must not erase the
    // sticky travel range by becoming the tallest item in the agenda grid.
    const height = Math.max(0, Math.floor(Math.min(innerHeight - strip - 2 * rem, rail.height, rail.bottom - strip - rem))) + "px";
    if (readingPane.style.getPropertyValue("--pane-height") !== height) readingPane.style.setProperty("--pane-height", height);
  }

  function schedulePanelMeasure() {
    if (panelMeasureFrame) return;
    panelMeasureFrame = requestAnimationFrame(() => { panelMeasureFrame = null; measurePanel(); });
  }

  async function poll() {
    if (polling || document.hidden || location.protocol === "file:") return;
    polling = true;
    try {
      const response = await fetch("./status.json", {cache: "no-store", credentials: "same-origin", signal: AbortSignal.timeout(4000)});
      if (!response.ok) throw new Error("status");
      const state = await response.json();
      if (state.version !== 1 || typeof state.phase !== "string") throw new Error("schema");
      renderFeedback(state);
    } catch (_) {
      renderFeedback({...lastFeedback, phase: "offline"});
    } finally {
      polling = false;
    }
  }

  function refresh() {
    const url = new URL(location.href);
    url.searchParams.set("tab", activeTab);
    if (selected) url.searchParams.set("block", selected);
    if (drawer.open) url.searchParams.set("open", "1");
    else url.searchParams.delete("open");
    url.searchParams.set("v", Date.now().toString());
    location.assign(url.href);
  }

  document.addEventListener("click", e => {
    const control = e.target.closest("button, a");
    if (!control) return;
    if (control.classList.contains("tab")) tab(control.id.slice(4));
    if (control.id === "jump-current") {
      const current = document.querySelector("#day-thread .is-now[data-block]");
      if (current) {
        tab("today");
        const caller = agendaButton(current.dataset.block);
        caller.scrollIntoView({block: "center"});
        select(current.dataset.block);
        if (!drawer.open) caller.focus({preventScroll: true});
      }
    }
    if (control.dataset.select) select(control.dataset.select);
    if (control.hasAttribute("data-close-drawer")) drawer.close();
    if (control.hasAttribute("data-close-request")) requestDialog.close();
    if (control.hasAttribute("data-select-request")) {
      document.getElementById("request-text").focus();
      document.getElementById("request-text").select();
    }
    if (control.dataset.ask) copyRequest(control.dataset.ask);
    if (control.dataset.recovery) {
      const action = control.dataset.recovery;
      if (action === "refresh") refresh();
      else copyRequest(action === "retry" ? L.retry_ask : action === "verify_action" ? L.verify_ask : L.refresh_ask);
    }
    if (control.matches('a[href^="#"]')) {
      const target = document.getElementById(control.getAttribute("href").slice(1));
      if (!target) return;
      e.preventDefault();
      const panel = target.closest(".view");
      if (panel) tab(panel.id.slice(5));
      for (let ancestor = target.parentElement; ancestor; ancestor = ancestor.parentElement) {
        if (ancestor.tagName === "DETAILS") ancestor.open = true;
      }
      if (target.tagName === "DETAILS") target.open = true;
      const destination = (target.tagName === "DETAILS" ? target.querySelector(":scope > summary") : target.querySelector(":scope > h2, :scope > h3")) || target;
      destination.tabIndex = -1;
      destination.focus({preventScroll: true});
      destination.scrollIntoView({block: "start"});
    }
  });
  document.querySelector(".tabs").addEventListener("keydown", e => {
    if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(e.key)) return;
    e.preventDefault();
    tab(e.key === "Home" ? "today" : e.key === "End" ? "pending" : activeTab === "today" ? "pending" : "today", true);
  });

  function clock() {
    const local = D.timezone ? new Date() : new Date(Date.now() + D.offset_minutes * 60000);
    const parts = new Intl.DateTimeFormat("en-CA", {timeZone: D.timezone || "UTC", year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hour12: false}).formatToParts(local);
    const fields = Object.fromEntries(parts.map(p => [p.type, p.value]));
    const today = fields.year + "-" + fields.month + "-" + fields.day;
    const old = document.getElementById("old-day-note");
    old.hidden = today === D.date;
    old.textContent = L.old_view;
    const minute = (Number(fields.hour) % 24) * 60 + Number(fields.minute);
    document.getElementById("clock").textContent = today === D.date ? fields.hour + ":" + fields.minute : "";
    const dot = document.querySelector(".nowdot");
    const travel = document.querySelector(".travel");
    const asMinutes = s => Number(s.slice(0, 2)) * 60 + Number(s.slice(3));
    const stops = [...document.querySelectorAll(".stop[data-block]")];
    let current = null;
    for (const stop of stops) {
      const start = asMinutes(stop.dataset.start), end = asMinutes(stop.dataset.end);
      const on = today === D.date && start <= minute && minute < end;
      stop.classList.toggle("is-now", on);
      stop.classList.toggle("is-past", today === D.date && minute >= end);
      const control = stop.querySelector(".blk");
      control.querySelector("[data-current-cue]").hidden = !on;
      if (on) control.setAttribute("aria-current", "time");
      else control.removeAttribute("aria-current");
      const label = agendaLabels.get(control) + (on ? " · " + L.now : "");
      if (control.getAttribute("aria-label") !== label) control.setAttribute("aria-label", label);
      if (on) current = stop;
    }
    const jump = document.getElementById("jump-current");
    jump.hidden = !current;
    if (current) jump.setAttribute("aria-label", L.jump_now + " · " + current.querySelector(".b-title").textContent);
    dot.hidden = !current;
    if (current) {
      const from = asMinutes(current.dataset.start), until = asMinutes(current.dataset.end);
      const y = current.offsetTop + Math.min(current.offsetHeight - 5, 12 + (minute - from) / (until - from) * Math.max(0, current.offsetHeight - 20));
      dot.style.top = y + "px";
      travel.style.height = Math.max(0, y - 16) + "px";
    } else travel.style.height = today === D.date && minute >= asMinutes(D.end) ? (document.getElementById("day-thread").offsetHeight - 28) + "px" : "0px";
    return current?.dataset.block;
  }

  const currentBlock = clock();
  const defaultBlock = D.blocks.find(b => !agendaButton(b.id)?.closest(".stop").classList.contains("is-done"))?.id || D.blocks[0]?.id;
  select(detailNode(params.get("block")) ? params.get("block") : currentBlock || defaultBlock, params.get("open") === "1");
  tab(params.get("tab") === "pending" ? "pending" : "today");
  renderFeedback(D.feedback);
  if (location.protocol === "file:") document.getElementById("live-note").textContent = L.file_mode;
  else {
    poll();
    pollTimer = setInterval(poll, 3000);
    document.addEventListener("visibilitychange", () => { if (!document.hidden) poll(); });
  }
  const clockTimer = setInterval(clock, 30000);
  const layoutObserver = typeof ResizeObserver === "function" ? new ResizeObserver(measureFeedback) : null;
  layoutObserver?.observe(feedback);
  layoutObserver?.observe(dayThread);
  window.addEventListener("scroll", schedulePanelMeasure, {passive: true});
  window.addEventListener("resize", () => { measureFeedback(); clock(); });
  window.addEventListener("pagehide", () => { clearInterval(pollTimer); clearInterval(clockTimer); layoutObserver?.disconnect(); if (panelMeasureFrame) cancelAnimationFrame(panelMeasureFrame); });
})();
