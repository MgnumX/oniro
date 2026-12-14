const $input = document.getElementById("input");
const $send = document.getElementById("send");
const $status = document.getElementById("status");
const $list = document.getElementById("list");
const $healthPill = document.getElementById("healthPill");
const $insightsPanel = document.getElementById("insightsPanel");
const $topTags = document.getElementById("topTags");
const $searchInput = document.getElementById("searchInput");
const $moodFilter = document.getElementById("moodFilter");
const $activeTagPill = document.getElementById("activeTagPill");
const $lucidToggle = document.getElementById("lucidToggle");
const $lensSelect = document.getElementById("lensSelect");
const $undoToast = document.getElementById("undoToast");
const $undoBtn = document.getElementById("undoBtn");
const $importInput = document.getElementById("importInput");

const REDUCED = matchMedia("(prefers-reduced-motion: reduce)").matches;
const SP = { type: "spring", bounce: 0, duration: 0.4 };
const { rubberband, shouldCommit } = window.oniroPhysics;

let statusTimer;
let selectedMood = null;
let isLucid = false;
let activeTag = "";
let dreamsCache = [];
let undoPayload = null;
let undoTimer = null;

function setStatus(msg, isError) {
  clearTimeout(statusTimer);
  $status.textContent = msg || "";
  $status.classList.toggle("error", !!isError);
  $status.classList.remove("done");
}

function announce(msg) {
  setStatus(msg);
  $status.classList.add("done");
  statusTimer = setTimeout(() => setStatus(""), 3000);
}

function esc(s) {
  return String(s ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function mdToHtml(md) {
  const html = esc(md)
    .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
    .replace(/\*(.+?)\*/g, "<em>$1</em>")
    .replace(/(?:^|\n)[-*]\s+([^\n]+)/g, "\n<p>• $1</p>");
  return html
    .split(/\n{2,}/)
    .map((block) => (block.trim().startsWith("<p>") ? block : `<p>${block.trim()}</p>`))
    .join("");
}

function formatDate(iso) {
  const clean = String(iso || "").replace(" ", "T");
  const d = new Date(clean.endsWith("Z") ? clean : clean + "Z");
  return Number.isNaN(d.getTime())
    ? String(iso || "")
    : d.toLocaleString("es", { dateStyle: "short", timeStyle: "short" });
}

function refreshHealth() {
  fetch("/api/health")
    .then((r) => r.json())
    .then((h) => {
      if (h.mode === "demo") {
        $healthPill.textContent = "Modo demo local";
        $healthPill.className = "health-pill demo";
      } else if (h.reachable) {
        $healthPill.textContent = `LLM activo · ${h.model}`;
        $healthPill.className = "health-pill ok";
      } else {
        $healthPill.textContent = "Solo guardado local (LLM offline)";
        $healthPill.className = "health-pill warn";
      }
    })
    .catch(() => {
      $healthPill.textContent = "Modo local";
    });
}

function refreshInsights() {
  fetch("/api/insights")
    .then((r) => r.json())
    .then((ins) => {
      if (!ins.total_dreams) {
        $insightsPanel.classList.add("hidden");
        return;
      }
      $insightsPanel.classList.remove("hidden");
      document.getElementById("statTotal").textContent = String(ins.total_dreams);
      document.getElementById("statLucid").textContent = String(ins.lucid_count);
      document.getElementById("statStreak").textContent = String(ins.streak_days);

      $topTags.innerHTML = (ins.top_tags || [])
        .map((t) => `<button type="button" class="tag-chip ${activeTag === t.tag ? "active" : ""}" data-filter-tag="${esc(t.tag)}">#${esc(t.tag)} <span>${t.count}</span></button>`)
        .join("");
    })
    .catch(() => {});
}

function renderCardHtml(d) {
  const badges = [];
  if (d.mood) badges.push(`<span class="badge-meta">${esc(d.mood)}</span>`);
  if (d.lucid) badges.push(`<span class="badge-meta lucid">✦ lúcido</span>`);
  const tagsHtml = (d.tags || []).length
    ? `<div class="card-tags">${d.tags.map((t) => `<button type="button" class="tag-chip" data-filter-tag="${esc(t)}">#${esc(t)}</button>`).join("")}</div>`
    : "";

  return `
    <article class="dream" data-id="${d.id}">
      <div class="swipe-bg">Borrar</div>
      <div class="dream-card">
        <div class="meta">
          <span class="date">${esc(formatDate(d.created_at))}</span>
          <span class="meta-right">${badges.join(" ")} <span>#${d.id}</span></span>
        </div>
        <div class="text">${esc(d.text)}</div>
        ${
          d.interpretation
            ? `<div class="interpret">${mdToHtml(d.interpretation)}</div>`
            : `<p class="pending-hint">Sin interpretación aún</p>`
        }
        ${tagsHtml}
        <div class="actions">
          <button type="button" data-act="reint">Reinterpretar</button>
          <button type="button" data-act="edit">Editar</button>
          <button type="button" data-act="del" class="danger">Borrar</button>
        </div>
      </div>
    </article>`;
}

function render() {
  const params = new URLSearchParams();
  const q = $searchInput.value.trim();
  const mood = $moodFilter.value;
  if (q) params.set("q", q);
  if (mood) params.set("mood", mood);
  if (activeTag) params.set("tag", activeTag);

  if (activeTag) {
    $activeTagPill.textContent = `#${activeTag} ×`;
    $activeTagPill.classList.remove("hidden");
  } else {
    $activeTagPill.classList.add("hidden");
  }

  const qs = params.toString();
  fetch("/api/dreams" + (qs ? "?" + qs : ""))
    .then((r) => r.json())
    .then((dreams) => {
      dreamsCache = dreams;
      if (!dreams.length) {
        const filtered = !!(q || mood || activeTag);
        $list.innerHTML = filtered
          ? `<div class="empty">No hay sueños que coincidan con tu filtro.</div>`
          : `<div class="empty">Aún no hay sueños guardados.<br>Cuéntame el primero o prueba el atlas.<br><button type="button" class="seed-btn" id="btnSeedDemo">Cargar 4 sueños de ejemplo</button></div>`;
        refreshInsights();
        return;
      }
      $list.innerHTML = dreams.map(renderCardHtml).join("");
      const cards = [...$list.querySelectorAll(".dream-card")];
      if (!REDUCED) {
        cards.forEach((el, i) =>
          Motion.animate(
            el,
            { scale: [0.97, 1], y: [8, 0], opacity: [0, 1] },
            { ...SP, delay: Math.min(i, 6) * 35 }
          ));
        cards.forEach(swipeCard);
      }
      refreshInsights();
    })
    .catch(() => setStatus("No se pudieron cargar los sueños.", true));
}

function swipeCard(card) {
  const dream = card.closest(".dream");
  const width = dream.offsetWidth;
  const T = width * 0.35;
  let startX = null;
  let startY = 0;
  let sx = 0;
  let active = false;
  let last = null;
  let anim = null;

  const stop = () => { if (anim) { anim.stop(); anim = null; } };

  card.addEventListener("pointerdown", (e) => {
    if (e.target.closest("button, textarea, input")) return;
    if (e.pointerType === "mouse" && e.button !== 0) return;
    startX = e.clientX;
    startY = e.clientY;
    sx = 0;
    active = false;
    last = null;
    card.setPointerCapture(e.pointerId);
  });

  card.addEventListener("pointermove", (e) => {
    if (startX == null) return;
    const dx = e.clientX - startX;
    const dy = e.clientY - startY;
    if (!active) {
      if (Math.abs(dx) < 10 && Math.abs(dy) < 10) return;
      if (Math.abs(dy) > Math.abs(dx)) { startX = null; return; }
      active = true;
    }
    e.preventDefault();
    stop();
    sx = dx;
    const t = dx > T ? T + rubberband(dx - T, width)
      : dx < -T ? -T - rubberband(-dx - T, width) : dx;
    anim = Motion.animate(card, { x: t, rotate: Math.max(-2, Math.min(2, (dx / width) * 2)) }, SP);
    const now = performance.now();
    last = last ? { x: t, t: now, v: (t - last.x) / Math.max(1, now - last.t) } : { x: t, t: now, v: 0 };
  });

  card.addEventListener("pointerup", () => {
    if (startX == null) return;
    const dx = sx;
    const vel = last ? last.v * 1000 : 0;
    startX = null;
    if (!active) return;
    active = false;
    stop();
    if (shouldCommit(dx, vel, width)) {
      if (navigator.vibrate) navigator.vibrate(10);
      anim = Motion.animate(
        card,
        { x: dx > 0 ? width + 120 : -(width + 120), rotate: dx > 0 ? 2 : -2 },
        { ...SP, bounce: 0.2, velocity: vel, onComplete: () => deleteWithUndo(Number(dream.dataset.id)) }
      );
    } else {
      anim = Motion.animate(card, { x: 0, rotate: 0 }, { ...SP, velocity: vel });
    }
  });

  card.addEventListener("pointercancel", () => {
    if (startX == null) return;
    startX = null;
    if (active) { active = false; stop(); anim = Motion.animate(card, { x: 0, rotate: 0 }, SP); }
  });
}

function showUndoToast(dreamObj) {
  clearTimeout(undoTimer);
  undoPayload = dreamObj;
  $undoToast.classList.remove("hidden");
  undoTimer = setTimeout(() => {
    $undoToast.classList.add("hidden");
    undoPayload = null;
  }, 6000);
}

function deleteWithUndo(id) {
  const snapshot = dreamsCache.find((d) => d.id === id);
  fetch(`/api/dreams/${id}`, { method: "DELETE" })
    .then(() => {
      announce("Sueño borrado.");
      if (snapshot) showUndoToast(snapshot);
      render();
    })
    .catch(() => setStatus("No se pudo borrar el sueño.", true));
}

async function consumeSse(url, bodyObj, onEvent) {
  const resp = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(bodyObj),
  });
  if (!resp.ok || !resp.body) throw new Error("stream_error");

  const reader = resp.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const frames = buffer.split("\n\n");
    buffer = frames.pop() || "";

    for (const frame of frames) {
      let ev = "message";
      let dataStr = "";
      for (const line of frame.split("\n")) {
        if (line.startsWith("event:")) ev = line.slice(6).trim();
        else if (line.startsWith("data:")) dataStr += line.slice(5).trim();
      }
      if (dataStr) {
        try { onEvent(ev, JSON.parse(dataStr)); } catch (_) {}
      }
    }
  }
}

async function sendDream() {
  const text = $input.value.trim();
  if (!text) return;

  $input.value = "";
  $send.disabled = true;
  setStatus("Guardando e interpretando en vivo…");

  let streamEl = null;
  let acc = "";

  try {
    await consumeSse(
      "/api/dreams/stream",
      { text, mood: selectedMood, lucid: isLucid, lens: $lensSelect.value },
      (ev, data) => {
        if (ev === "dream") {
          const empty = $list.querySelector(".empty");
          if (empty) $list.innerHTML = "";
          $list.insertAdjacentHTML("afterbegin", renderCardHtml(data));
          const card = $list.querySelector(`.dream[data-id="${data.id}"] .dream-card`);
          if (card) {
            const hint = card.querySelector(".pending-hint");
            if (hint) {
              hint.outerHTML = `<div class="interpret streaming"></div>`;
              streamEl = card.querySelector(".interpret");
            }
          }
        } else if (ev === "chunk" && streamEl) {
          acc += data.delta || "";
          streamEl.innerHTML = mdToHtml(acc);
        } else if (ev === "done") {
          if (navigator.vibrate) navigator.vibrate(10);
          announce("Sueño guardado e interpretado.");
          render();
        } else if (ev === "fallback") {
          setStatus("Sueño guardado localmente; el LLM no respondió.", true);
          render();
        }
      }
    );
  } catch (_) {
    setStatus("No se pudo conectar con el servidor.", true);
  } finally {
    $send.disabled = !$input.value.trim();
  }
}

document.getElementById("moodChips").addEventListener("click", (e) => {
  const btn = e.target.closest("[data-mood]");
  if (!btn) return;
  const val = btn.dataset.mood;
  selectedMood = selectedMood === val ? null : val;
  document.querySelectorAll("#moodChips .chip").forEach((c) => {
    c.classList.toggle("active", c.dataset.mood === selectedMood);
  });
});

$lucidToggle.addEventListener("click", () => {
  isLucid = !isLucid;
  $lucidToggle.classList.toggle("active", isLucid);
  $lucidToggle.setAttribute("aria-pressed", String(isLucid));
});

$send.addEventListener("click", sendDream);
$input.addEventListener("input", () => { $send.disabled = !$input.value.trim(); });
$input.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) sendDream();
});

let searchDebounce;
$searchInput.addEventListener("input", () => {
  clearTimeout(searchDebounce);
  searchDebounce = setTimeout(render, 180);
});
$moodFilter.addEventListener("change", render);
$activeTagPill.addEventListener("click", () => { activeTag = ""; render(); });

$topTags.addEventListener("click", (e) => {
  const btn = e.target.closest("[data-filter-tag]");
  if (!btn) return;
  const tag = btn.dataset.filterTag;
  activeTag = activeTag === tag ? "" : tag;
  render();
});

$undoBtn.addEventListener("click", () => {
  if (!undoPayload) return;
  const payload = undoPayload;
  undoPayload = null;
  $undoToast.classList.add("hidden");
  fetch("/api/dreams/import", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ dreams: [payload] }),
  }).then(() => {
    announce("Sueño restaurado.");
    render();
  });
});

$importInput.addEventListener("change", async (e) => {
  const file = e.target.files?.[0];
  if (!file) return;
  try {
    const parsed = JSON.parse(await file.text());
    const r = await fetch("/api/dreams/import", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(parsed),
    });
    if (!r.ok) throw new Error();
    const res = await r.json();
    announce(`Importados ${res.imported} sueños.`);
    render();
  } catch (_) {
    setStatus("El archivo JSON no tiene un formato válido de oniro.", true);
  } finally {
    e.target.value = "";
  }
});

$list.addEventListener("click", async (e) => {
  if (e.target.id === "btnSeedDemo") {
    await fetch("/api/dreams/demo-seed", { method: "POST" });
    announce("Sueños de ejemplo cargados.");
    render();
    return;
  }

  const tagBtn = e.target.closest("[data-filter-tag]");
  if (tagBtn) {
    const tag = tagBtn.dataset.filterTag;
    activeTag = activeTag === tag ? "" : tag;
    render();
    return;
  }

  const btn = e.target.closest("[data-act]");
  if (!btn) return;
  const dreamEl = btn.closest(".dream");
  const id = Number(dreamEl.dataset.id);
  const act = btn.dataset.act;

  if (act === "del") {
    if (!btn.classList.contains("confirm")) {
      btn.classList.add("confirm");
      btn.textContent = "¿Seguro?";
      btn._activatedAt = Date.now();
      btn._t = setTimeout(() => { btn.classList.remove("confirm"); btn.textContent = "Borrar"; }, 3000);
      return;
    }
    if (Date.now() - btn._activatedAt < 400) return;
    deleteWithUndo(id);
    return;
  }

  if (act === "edit") {
    const textDiv = dreamEl.querySelector(".text");
    const current = textDiv.textContent;
    textDiv.innerHTML = `<textarea class="inline-edit" rows="3">${esc(current)}</textarea>
      <div class="inline-edit-actions">
        <button type="button" data-save-edit="${id}">Guardar</button>
        <button type="button" data-cancel-edit="1">Cancelar</button>
      </div>`;
    return;
  }

  if (act === "reint") {
    btn.disabled = true;
    const card = dreamEl.querySelector(".dream-card");
    let box = card.querySelector(".interpret");
    if (!box) {
      const hint = card.querySelector(".pending-hint");
      if (hint) {
        hint.outerHTML = `<div class="interpret streaming"></div>`;
        box = card.querySelector(".interpret");
      }
    } else {
      box.classList.add("streaming");
    }
    let acc = "";
    try {
      await consumeSse(`/api/dreams/${id}/interpret/stream`, { lens: $lensSelect.value }, (ev, data) => {
        if (ev === "chunk" && box) {
          acc += data.delta || "";
          box.innerHTML = mdToHtml(acc);
        } else if (ev === "done") {
          announce("Sueño reinterpretado.");
          render();
        } else if (ev === "fallback") {
          setStatus("No se pudo reinterpretar (LLM offline).", true);
          render();
        }
      });
    } catch (_) {
      setStatus("No se pudo reinterpretar.", true);
    } finally {
      btn.disabled = false;
    }
  }
});

$list.addEventListener("click", async (e) => {
  const saveBtn = e.target.closest("[data-save-edit]");
  if (saveBtn) {
    const id = saveBtn.dataset.saveEdit;
    const ta = saveBtn.closest(".dream").querySelector(".inline-edit");
    const nextText = ta.value.trim();
    if (!nextText) return;
    await fetch(`/api/dreams/${id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text: nextText }),
    });
    announce("Sueño actualizado.");
    render();
  } else if (e.target.closest("[data-cancel-edit]")) {
    render();
  }
});

document.addEventListener("keydown", (e) => {
  if (e.key === "/" && document.activeElement.tagName !== "TEXTAREA" && document.activeElement.tagName !== "INPUT") {
    e.preventDefault();
    $searchInput.focus();
  }
});

refreshHealth();
render();

if ("serviceWorker" in navigator) {
  navigator.serviceWorker.register("/sw.js").catch(() => {});
}
