/* app.js - page-by-page deck, renders the Python-built Plotly charts, binds the computed
   numbers into the narrative and drives the 3D ribbon controls. No numbers are typed by
   hand: every [data-s] element is filled from window.STATS (built by build_dashboard.py). */
(function () {
  const S = window.STATS, C = window.CHARTS;
  const $ = (q, el = document) => el.querySelector(q), $$ = (q, el = document) => [...el.querySelectorAll(q)];
  const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const pad2 = (n) => String(n).padStart(2, "0");
  const flag = (c) => S.iso2 && S.iso2[c] ? `<img src="assets/flags/${S.iso2[c]}.png" alt="" loading="lazy">` : "";

  // ---- bind numbers ----
  const fmt = (v) => Array.isArray(v) ? v.join(", ") : v;
  $$("[data-s]").forEach((el) => {
    const k = el.dataset.s; let v = S[k];
    if (v === undefined) { console.warn("missing stat", k); return; }
    if (el.dataset.sign && typeof v === "number" && v > 0) v = "+" + v;
    el.textContent = fmt(v);
  });

  // ---- count-up KPIs (run when their page opens) ----
  function countUp(root) {
    $$("[data-count]", root).forEach((el) => {
      if (el.dataset.done) return; el.dataset.done = 1;
      const end = Number(S[el.dataset.count]); const sign = el.dataset.sign && end > 0 ? "+" : "";
      const dec = String(S[el.dataset.count]).includes(".") ? 1 : 0;
      if (reduce) { el.textContent = sign + end.toFixed(dec); return; }
      const t0 = performance.now() + 350, dur = 1500;
      (function tick(now) {
        const k = Math.min(1, Math.max(0, (now - t0) / dur)), e = 1 - Math.pow(1 - k, 4);
        el.textContent = sign + (end * e).toFixed(dec);
        if (k < 1) requestAnimationFrame(tick);
      })(performance.now());
    });
  }

  // ---- split big headings into masked words ----
  function splitWords(el, base) {
    let i = 0;
    (function walk(node) {
      [...node.childNodes].forEach((n) => {
        if (n.nodeType === 3) {
          const parts = n.textContent.split(/(\s+)/);
          const frag = document.createDocumentFragment();
          parts.forEach((p) => {
            if (!p) return;
            if (/^\s+$/.test(p)) { frag.appendChild(document.createTextNode(" ")); return; }
            const w = document.createElement("span"); w.className = "wd";
            const s = document.createElement("span"); s.textContent = p; s.style.setProperty("--i", i++);
            w.appendChild(s); frag.appendChild(w);
          });
          n.replaceWith(frag);
        } else if (n.nodeType === 1 && n.tagName !== "BR") walk(n);
      });
    })(el);
    el.style.setProperty("--d", base);
  }
  $$(".cover-h .l1, .cover-h .l2, .sk-left h2, .intro h2, .m-left h2").forEach((h, k) => {
    const d = getComputedStyle(h.closest(".a") || h).getPropertyValue("--d") || "0s";
    splitWords(h, h.classList.contains("l2") ? "calc(" + d + " + .15s)" : d);
  });

  // ---- significance cards ----
  const sigEl = $("#sig");
  if (sigEl) {
    const rows = [...S.significant].sort((a, b) => b["Direction of Change"] - a["Direction of Change"]);
    sigEl.innerHTML = rows.map((r) => {
      const d = r["Direction of Change"], cls = d > 0 ? "imp" : "dec";
      const name = (S.name_by_iso3 && S.name_by_iso3[r.ISO3]) || r.Country;
      return `<div class="${cls}"><div class="c">${flag(name)}${name}</div><div class="d">${d > 0 ? "+" : ""}${d}</div>
        <div class="r">${r["CPI score for reference year"]} (${r["Reference Year"]}) → ${r.CPI2025} (2025)<br>${r.Category === "Improver" ? "Significant improver" : "Significant decliner"}</div></div>`;
    }).join("");
  }

  // ---- data dictionary ----
  const dt = $("#dict tbody");
  if (dt) dt.innerHTML = S.dictionary.map((r) => `<tr><td>${r.variable}</td><td>${r.type}</td><td>${r.description}</td><td>${r.file}</td></tr>`).join("");

  // ---- charts ----
  const config = { displaylogo: false, responsive: true, modeBarButtonsToRemove: ["select2d", "lasso2d", "autoScale2d", "toggleSpikelines"],
    toImageButtonOptions: { format: "png", scale: 2 } };
  const drawn = new Set(), sizes = new Map(), touch = matchMedia("(pointer: coarse)").matches;
  const isSmall = (el) => (el.closest(".cv") || el).clientWidth < 600;
  // Same Python figure, refitted for a narrow panel: margins, labels, flags and legend. Data is untouched.
  function layoutFor(fig, el, small) {
    const L = JSON.parse(JSON.stringify(fig.layout)); L.autosize = true; delete L.height;
    if (touch) L.dragmode = false; // let a finger scroll the page over a chart
    if (!small) return L;
    const m = L.margin, wide = m.l >= 190, named = fig.data.filter((d) => d.name && d.showlegend !== false && d.visible !== false).length, menu = L.updatemenus && L.updatemenus[0];
    const ends = m.r >= 140; // country names at the right-hand end of the lines
    m.l = wide ? 160 : m.l > 100 ? 112 : Math.min(m.l, 46); m.r = ends ? 112 : wide ? 14 : Math.min(m.r, 80); m.t = Math.max(m.t, 36);
    const pw = Math.max(80, el.clientWidth - m.l - m.r);
    const fit = (o) => {
      (o.annotations || []).forEach((a) => {
        a.font = Object.assign({}, a.font, { size: Math.min((a.font && a.font.size) || 12, 12) });
        if (/^Low/.test(a.text)) a.text = a.text.replace(/ \(.*/, ""); if (a.text === "2012 baseline") a.visible = false;
        if (a.xshift > 40) a.xshift = 30;
        if (wide && a.yref === "paper") Object.assign(a, { x: 1, xref: "paper", xanchor: "right", align: "right" });
        a.text = a.text.replace(". ", "<br>").replace(" (reference year in hover)", "").replace("TI marks the change as statistically", "statistically");
      });
      (o.images || []).forEach((g) => { g.sizex = 20 / pw; if (g.x < 0) g.x = -5 / pw; else g.x = 1 + 6 / pw; });
    };
    fit(L);
    (L.annotations || []).forEach((a) => { if (/World average/.test(a.text)) a.ay = 108; if (/<b>Malaysia<\/b>/.test(a.text) && a.ay === -100) a.ay = -122; });
    [L.xaxis, L.yaxis].forEach((x) => { if (x && x.title && x.title.text) x.title.font = Object.assign({}, x.title.font, { size: 12 }); });
    if (L.xaxis.title && /\s\(/.test(L.xaxis.title.text || "")) { L.xaxis.title.text = L.xaxis.title.text.replace(/\s+\(/, "<br>(").replace("Score given by each source", "Source score").replace("further right", "right").replace("kinder to Malaysia", "kinder"); m.b += 20; }
    if (L.xaxis && L.xaxis.dtick === 1) { L.xaxis.dtick = 3; L.xaxis.tick0 = 2013; } else if (L.xaxis && L.xaxis.dtick === 2) L.xaxis.dtick = 4;
    if (wide) L.yaxis.tickfont.size = 11.5;
    if (menu) {
      menu.xanchor = "left"; menu.x = -(m.l - 6) / pw; (menu.buttons || []).forEach((b) => b.args[1] && fit(b.args[1])); menu.font.size = 12.5;
      if (wide) { m.t = 104; menu.x = 0; menu.xanchor = "center"; menu.y = 1; menu.yanchor = "bottom"; menu.pad = { b: 44 }; }
    }
    if (named > 2) { m.t = 30 + named * 19; L.legend = Object.assign({}, L.legend, { x: 0, xanchor: "left", y: 1.04, yanchor: "bottom" }); }
    else if (named && menu) { m.t = 108; menu.y = 1; menu.yanchor = "bottom"; menu.pad = { b: 54 }; L.legend = Object.assign({}, L.legend, { x: 0, xanchor: "left", y: 1.02, yanchor: "bottom" }); }
    return L;
  }
  // crossing between narrow and wide (rotating a phone, resizing the window) refits the charts
  let rz; addEventListener("resize", () => { clearTimeout(rz); rz = setTimeout(() => {
    $$(".plot[data-chart]").forEach((el) => {
      const id = el.dataset.chart; if (!drawn.has(id) || !el.offsetParent) return;
      if (sizes.get(id) !== isSmall(el) || isSmall(el)) { Plotly.purge(el); drawn.delete(id); draw(el); }
    });
  }, 200); });
  function draw(el) {
    const id = el.dataset.chart; if (!C[id] || !window.Plotly) return;
    if (drawn.has(id) && sizes.get(id) === isSmall(el)) { Plotly.Plots.resize(el); return; }
    if (drawn.has(id)) Plotly.purge(el);
    drawn.add(id);
    const fig = C[id];
    const small = isSmall(el), layout = layoutFor(fig, el, small); sizes.set(id, small);
    Plotly.newPlot(el, fig.data, layout, small ? Object.assign({}, config, { displayModeBar: false }) : config).then(() => {
      themeMenus(el);
      el.on("plotly_afterplot", () => themeMenus(el));
      el.on("plotly_buttonclicked", () => setTimeout(() => themeMenus(el), 30));
    });
  }
  // Plotly hard-codes a near-white fill for the active menu button; restyle it in gold.
  function themeMenus(el) {
    el.querySelectorAll(".updatemenu-button").forEach((b) => {
      const r = b.querySelector("rect"), t = b.querySelector("text");
      if (!r) return;
      const active = /rgb\(244, 250, 255\)|#F4FAFF|rgb\(240, 182, 58\)|#f0b63a/i.test(r.style.fill || r.getAttribute("fill") || "");
      r.style.fill = active ? "#f0b63a" : "#3a1429";
      if (t) { t.style.fill = active ? "#22081a" : "#fbf1ea"; t.style.fontWeight = active ? "700" : "400"; }
    });
  }
  function drawVisible(root) { $$(".cv.on .plot[data-chart]", root).forEach(draw); }

  // chart tabs
  $$(".cpanel").forEach((panel) => {
    const views = $$(".cv", panel);
    const bar = document.createElement("div"); bar.className = "ctabs"; bar.setAttribute("role", "tablist");
    views.forEach((v, i) => {
      const b = document.createElement("button"); b.type = "button"; b.setAttribute("role", "tab");
      b.innerHTML = `${v.dataset.tab}`;
      b.addEventListener("click", () => show(i)); bar.appendChild(b);
    });
    panel.prepend(bar);
    function show(i) {
      views.forEach((v, k) => v.classList.toggle("on", k === i));
      [...bar.children].forEach((b, k) => { b.classList.toggle("on", k === i); b.setAttribute("aria-selected", k === i); });
      if (panel.closest(".page").classList.contains("active")) requestAnimationFrame(() => drawVisible(panel));
    }
    show(0);
  });
  // evidence / why / limitation tabs
  $$(".ntabs").forEach((box) => {
    box.addEventListener("click", (e) => {
      const b = e.target.closest(".ntab-bar button"); if (!b) return;
      $$(".ntab-bar button", box).forEach((x) => x.classList.toggle("on", x === b));
      $$(".ntab", box).forEach((x) => x.classList.toggle("on", x.dataset.n === b.dataset.n));
    });
  });
  // method tabs
  const mTabs = $("#m-tabs");
  if (mTabs) {
    const mts = $$(".mt");
    mts.forEach((m, i) => {
      const b = document.createElement("button"); b.type = "button";
      b.innerHTML = `${m.dataset.tab}`;
      b.addEventListener("click", () => {
        mts.forEach((x, k) => x.classList.toggle("on", k === i));
        $$("button", mTabs).forEach((x, k) => x.classList.toggle("on", k === i));
        $(".m-panel").scrollTop = 0;
      });
      mTabs.appendChild(b);
    });
    mTabs.firstChild.click();
  }

  // ---- deck: page-by-page navigation ----
  const pages = $$(".page"), body = document.body;
  const menuList = $("#menu-list"), track = $("#rail-track");
  $("#rail-tot").textContent = pad2(pages.length - 1);
  pages.forEach((p, i) => {
    const li = document.createElement("li");
    li.innerHTML = `<a href="#${p.id}" data-go="${p.id}" style="transition-delay:${(i * 0.04).toFixed(2)}s"><span>${pad2(i)}</span>${p.dataset.title}</a>`;
    menuList.appendChild(li);
    const b = document.createElement("button"); b.type = "button"; b.title = p.dataset.title; b.setAttribute("aria-label", "Go to " + p.dataset.title);
    b.addEventListener("click", () => go(i)); track.appendChild(b);
  });
  let cur = -1, lastFlip = 0;
  function go(i) {
    i = Math.max(0, Math.min(pages.length - 1, i));
    if (i === cur) return;
    const prev = pages[cur], back = i < cur, p = pages[i];
    if (prev) {
      prev.classList.remove("active"); prev.classList.add("leaving"); prev.classList.toggle("back", back);
      setTimeout(() => prev.classList.remove("leaving", "back"), 520);
    }
    cur = i; lastFlip = performance.now(); body.classList.remove("scrolled");
    setTimeout(() => {
      p.classList.add("active"); $(".page-in", p).scrollTop = 0;
      countUp(p); setTimeout(() => drawVisible(p), 120);
    }, prev && !reduce ? 380 : 0);
    const m = p.dataset.mode;
    if (window.setSceneMode) window.setSceneMode(m);
    body.classList.toggle("deep", !["hero", "explore"].includes(m));
    body.classList.toggle("mode-end", m === "end");
    $$("a", menuList).forEach((a, k) => a.classList.toggle("on", k === i));
    [...track.children].forEach((b, k) => b.classList.toggle("on", k === i));
    $("#rail-cur").textContent = pad2(i);
    $(".pg.prev").disabled = i === 0; $(".pg.next").disabled = i === pages.length - 1;
    $("#foot-hint").textContent = i === pages.length - 1 ? "End" : (pages[i + 1].dataset.title.replace("&amp;", "&"));
    history.replaceState(null, "", "#" + p.id);
    closeMenu();
  }
  const step = (d) => go(cur + d);
  $$(".pg").forEach((b) => b.addEventListener("click", () => step(Number(b.dataset.step))));
  document.addEventListener("click", (e) => {
    const a = e.target.closest("[data-go]"); if (!a) return;
    e.preventDefault(); go(pages.findIndex((p) => p.id === a.dataset.go));
  });

  // menu
  const navBtn = $(".navbtn");
  function closeMenu() { body.classList.remove("menu-open"); navBtn.setAttribute("aria-expanded", "false"); }
  navBtn.addEventListener("click", () => { const o = body.classList.toggle("menu-open"); navBtn.setAttribute("aria-expanded", String(o)); });

  // wheel / keys / swipe - only flip when the content under the pointer cannot scroll further
  function scroller(el, dir) {
    for (; el && el !== document.body; el = el.parentElement) {
      if (el.classList && el.classList.contains("js-plotly-plot")) continue;
      const s = getComputedStyle(el);
      if (/(auto|scroll)/.test(s.overflowY) && el.scrollHeight > el.clientHeight + 2) {
        if (dir > 0 && el.scrollTop + el.clientHeight < el.scrollHeight - 2) return el;
        if (dir < 0 && el.scrollTop > 2) return el;
      }
    }
    return null;
  }
  let acc = 0, lastWheel = 0;
  addEventListener("wheel", (e) => {
    if (body.classList.contains("menu-open") || e.ctrlKey) return;
    const dir = Math.sign(e.deltaY); if (!dir) return;
    if (scroller(e.target, dir)) { acc = 0; return; }
    const now = performance.now();
    if (now - lastWheel > 220) acc = 0;
    lastWheel = now; acc += e.deltaY;
    if (now - lastFlip < 1100) return;
    if (Math.abs(acc) > 60) { acc = 0; step(dir); }
  }, { passive: true });
  addEventListener("keydown", (e) => {
    if (e.target.closest("input, textarea, select")) return;
    if (e.key === "Escape") return closeMenu();
    const nextK = ["ArrowDown", "PageDown", "ArrowRight"], prevK = ["ArrowUp", "PageUp", "ArrowLeft"];
    if (e.key === " " && !e.target.closest("button, a")) { e.preventDefault(); step(e.shiftKey ? -1 : 1); return; }
    if (nextK.includes(e.key) || prevK.includes(e.key)) {
      const dir = nextK.includes(e.key) ? 1 : -1;
      if ((e.key === "ArrowDown" || e.key === "ArrowUp") && scroller(document.activeElement !== body ? document.activeElement : $(".page.active .page-in"), dir)) return;
      e.preventDefault(); if (performance.now() - lastFlip > 450) step(dir);
    }
    if (e.key === "Home") go(0); if (e.key === "End") go(pages.length - 1);
  });
  let ty = null, tTarget = null;
  addEventListener("touchstart", (e) => { ty = e.touches[0].clientY; tTarget = e.target; }, { passive: true });
  addEventListener("touchend", (e) => {
    if (ty === null) return; const dy = ty - e.changedTouches[0].clientY; ty = null;
    if (Math.abs(dy) < 70) return; const dir = Math.sign(dy);
    if (!scroller(tTarget, dir)) step(dir);
  }, { passive: true });

  // ---- custom cursor over the open 3D space ----
  const cur3 = $(".cursor"), curLbl = $(".cursor .lbl");
  if (cur3 && matchMedia("(pointer: fine)").matches) {
    let mx = -200, my = -200, cx = -200, cy = -200;
    addEventListener("pointermove", (e) => { mx = e.clientX; my = e.clientY; }, { passive: true });
    (function loop() {
      cx += (mx - cx) * 0.2; cy += (my - cy) * 0.2;
      cur3.style.transform = `translate(${cx}px, ${cy}px)`;
      const t = body.classList.contains("dragging") ? "Rotating" : body.classList.contains("on-bar") ? "Click to focus" : "Drag to rotate";
      if (curLbl.textContent !== t) curLbl.textContent = t;
      requestAnimationFrame(loop);
    })();
  }

  // ---- 3D ribbon controls ----
  const spC = $("#sp-countries"), spInfo = $("#sp-info"), spAuto = $("#sp-auto");
  if (spC && S.matrix) {
    const M = S.matrix;
    spC.innerHTML = M.countries.map((c, i) => {
      const v = M.scores[i][M.scores[i].length - 1];
      return `<button type="button" data-c="${c}" class="${c === "Malaysia" ? "mys" : ""}">${flag(c)}${c}<b>${v ?? "–"}</b></button>`;
    }).join("");
    spC.addEventListener("click", (e) => { const b = e.target.closest("button"); if (b && window.sceneSelect) window.sceneSelect(b.dataset.c); });
    $$(".sp-tools button").forEach((b) => b.addEventListener("click", () => window.sceneControl && window.sceneControl(b.dataset.cmd)));
    const spark = (vals, col) => {
      const ok = vals.filter((v) => v != null), lo = Math.min(...ok) - 2, hi = Math.max(...ok) + 2;
      const w = 330, h = 44, pts = vals.map((v, i) => v == null ? null : [4 + i * (w - 8) / (vals.length - 1), h - 4 - ((v - lo) / (hi - lo)) * (h - 8)]);
      let d = "", pen = false;
      pts.forEach((p) => { if (!p) { pen = false; return; } d += (pen ? "L" : "M") + p[0].toFixed(1) + " " + p[1].toFixed(1); pen = true; });
      const dots = pts.map((p) => p ? `<circle cx="${p[0].toFixed(1)}" cy="${p[1].toFixed(1)}" r="2.2" fill="${col}"/>` : "").join("");
      return `<svg class="sp-spark" width="100%" viewBox="0 0 ${w} ${h}" preserveAspectRatio="none"><path d="${d}" fill="none" stroke="${col}" stroke-width="2" vector-effect="non-scaling-stroke" style=""/>${dots}</svg><span style="display:flex;justify-content:space-between;font-size:12px;color:var(--ink-3)"><span>2012</span><span>2025</span></span>`;
    };
    window.addEventListener("scene:state", (e) => {
      const { sel, auto } = e.detail;
      if (spAuto) { spAuto.textContent = auto ? "❚❚" : "▶"; spAuto.classList.toggle("on", !auto); }
      $$("button", spC).forEach((b) => b.classList.toggle("active", b.dataset.c === sel));
      if (!sel) { spInfo.innerHTML = ""; return; }
      const row = M.scores[M.countries.indexOf(sel)], okv = row.filter((v) => v != null);
      const first = row.find((v) => v != null), fy = M.years[row.indexOf(first)], last = row[row.length - 1];
      const ch = last - first, nMiss = row.filter((v) => v == null).length;
      spInfo.innerHTML = `<div class="sp-c">${flag(sel)}${sel}</div><span class="num">${first}</span> (${fy}) → <span class="num">${last}</span> (2025), ` +
        `<b class="${ch >= 0 ? "up" : "down"}">${ch > 0 ? "+" : ""}${ch}</b> points. Range ${Math.min(...okv)}–${Math.max(...okv)}` +
        (nMiss ? `, ${nMiss} years with no score` : "") + spark(row, sel === "Malaysia" ? "#f0b63a" : "#2fc0b4");
    });
    if (window.sceneControl) window.dispatchEvent(new CustomEvent("scene:state", { detail: { sel: null, auto: !reduce } }));
  }

  // fade a backdrop under the top bar once a page's content scrolls under it
  document.addEventListener("scroll", (e) => {
    if (e.target.classList && e.target.classList.contains("page-in")) body.classList.toggle("scrolled", e.target.scrollTop > 12);
  }, true);

  // ---- start ----
  const start = Math.max(0, pages.findIndex((p) => "#" + p.id === location.hash));
  go(start);
})();
