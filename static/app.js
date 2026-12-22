"use strict";
(() => {
  const $ = (s, el = document) => el.querySelector(s);
  const $$ = (s, el = document) => Array.from(el.querySelectorAll(s));
  const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const KEY = "daylight-read";

  // which stories this visitor already opened (kept only in this browser)
  let read = new Set();
  try { read = new Set(JSON.parse(localStorage.getItem(KEY) || "[]")); } catch (e) { /* private mode */ }
  const save = () => { try { localStorage.setItem(KEY, JSON.stringify([...read].slice(-500))); } catch (e) { /* ignore */ } };

  function paint() {
    $$(".card").forEach((c) => c.classList.toggle("seen", read.has(c.dataset.id)));
    const edition = $$(".edition .card");
    if (!edition.length) return;
    const n = edition.filter((c) => read.has(c.dataset.id)).length;
    $("#read-count").textContent = String(n);
    $(".done").classList.toggle("complete", n === edition.length);
  }

  const story = $("article.story");
  if (story) { read.add(story.dataset.id); save(); }

  document.addEventListener("click", (ev) => {
    const link = ev.target.closest(".card a");
    if (!link) return;
    read.add(link.closest(".card").dataset.id);
    save();
    paint();
  });

  // pictures that a publisher refuses to serve are removed instead of showing a broken icon
  const drop = (img) => { const box = img.closest(".thumb") || img; box.remove(); };
  $$(".card img, img.lead").forEach((img) => {
    if (img.complete && !img.naturalWidth) drop(img);
    else img.addEventListener("error", () => drop(img), { once: true });
  });

  // share
  document.addEventListener("click", async (ev) => {
    const b = ev.target.closest(".share");
    if (!b) return;
    const url = new URL(b.dataset.url, location.href).href;
    try {
      if (navigator.share) { await navigator.share({ title: b.dataset.title, url }); return; }
      await navigator.clipboard.writeText(url);
      b.textContent = "Link copied";
    } catch (e) {
      if (e && e.name === "AbortError") return;
      window.prompt("Copy this link", url);
    }
    setTimeout(() => { b.textContent = "Pass it on"; }, 2000);
  });

  // topic filter and search
  const cards = $$(".grid .card");
  const q = $("#q");
  const more = $("#more");
  const page = window.matchMedia("(max-width: 700px)").matches ? 8 : 18;
  let limit = page;
  let cat = "all";
  let place = "";
  function filter() {
    const needle = (q.value || "").trim().toLowerCase();
    let shown = 0;
    cards.forEach((c) => {
      const ok = (cat === "all" || c.dataset.cat === cat) && (!needle || c.dataset.text.includes(needle)) &&
        (!place || c.dataset.place.split("|").includes(place));
      if (ok) shown += 1;
      c.hidden = !ok || shown > limit;
      c.classList.remove("wait");
    });
    $("#none").hidden = shown > 0;
    more.hidden = shown <= limit;
    more.textContent = "Show more stories (" + (shown - limit) + " left)";
  }
  if (q) {
    more.addEventListener("click", () => { limit += page * 2; filter(); });
    q.addEventListener("input", () => { limit = page; filter(); });
    $$(".chips button").forEach((b) => b.addEventListener("click", () => {
      cat = b.dataset.cat;
      limit = page;
      $$(".chips button").forEach((o) => o.setAttribute("aria-pressed", String(o === b)));
      filter();
    }));
  }

  if (q) {
    $$(".places button").forEach((b) => b.addEventListener("click", () => {
      place = place === b.dataset.place ? "" : b.dataset.place;
      $$(".places button").forEach((o) => o.setAttribute("aria-pressed", String(o.dataset.place === place)));
      limit = page;
      filter();
      if (place) $("#all").scrollIntoView({ behavior: calm ? "auto" : "smooth" });
    }));
  }

  const surprise = $("#surprise");
  if (surprise) {
    surprise.addEventListener("click", () => {
      const pool = cards.filter((c) => !read.has(c.dataset.id));
      const list = pool.length ? pool : cards;
      if (!list.length) return;
      const c = list[Math.floor(Math.random() * list.length)];
      c.hidden = false;
      c.classList.remove("wait");
      c.scrollIntoView({ block: "center", behavior: calm ? "auto" : "smooth" });
      c.classList.add("flash");
      $("h3 a", c).focus({ preventScroll: true });
      setTimeout(() => c.classList.remove("flash"), 2600);
    });
  }

  // gentle reveal on scroll
  if (!calm && "IntersectionObserver" in window) {
    const io = new IntersectionObserver((entries) => entries.forEach((e) => {
      if (e.isIntersecting) { e.target.classList.remove("wait"); io.unobserve(e.target); }
    }), { rootMargin: "120px" });
    $$(".card").forEach((c) => {
      if (c.getBoundingClientRect().top > window.innerHeight) { c.classList.add("wait"); io.observe(c); }
    });
  }

  // count up the three numbers in the hero
  if (!calm) {
    $$(".pulse strong").forEach((el) => {
      const m = el.textContent.match(/^(\d+)(.*)$/);
      if (!m) return;
      const end = Number(m[1]), t0 = performance.now();
      const step = (t) => {
        const k = Math.min(1, (t - t0) / 900);
        el.textContent = Math.round(end * (1 - Math.pow(1 - k, 3))) + m[2];
        if (k < 1) requestAnimationFrame(step);
      };
      requestAnimationFrame(step);
    });
  }

  if (q) filter();
  paint();
})();
