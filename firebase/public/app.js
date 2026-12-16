(() => {
  "use strict";

  const API_BASE = "https://YOUR-RENDER-LINK.onrender.com";
  const $ = (s) => document.querySelector(s);
  const state = {
    info: null,
    mode: "video",
    quality: 0,
    heights: [],
    sizes: {},
    jobSig: "",
    fileSig: "",
    filesDirty: true,
    isPublic: false,
  };

  /* ---------- helpers ---------- */
  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({
      "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
    }[c]));
  }

  function fmtDur(sec) {
    sec = Math.max(0, Math.round(Number(sec) || 0));
    const h = Math.floor(sec / 3600);
    const m = Math.floor((sec % 3600) / 60);
    const s = sec % 60;
    const pad = (n) => String(n).padStart(2, "0");
    return h ? `${h}:${pad(m)}:${pad(s)}` : `${m}:${pad(s)}`;
  }

  function fmtMB(bytes) {
    if (!bytes) return "";
    const mb = bytes / (1024 * 1024);
    if (mb < 1) return `${Math.round(bytes / 1024)} KB`;
    return mb >= 1024 ? `${(mb / 1024).toFixed(1)} GB` : `${Math.round(mb)} MB`;
  }

  function parseTime(str) {
    if (str == null) return null;
    const s = String(str).trim().replace(",", ".");
    if (!s) return null;
    const p = s.split(":");
    if (p.length > 3) return null;
    let sec = 0;
    for (const part of p) {
      if (part === "" || isNaN(Number(part))) return null;
      sec = sec * 60 + Number(part);
    }
    return sec >= 0 ? sec : null;
  }

  let toastTimer;
  function toast(msg, isErr) {
    const el = $("#toast");
    el.textContent = msg;
    el.className = "toast show" + (isErr ? " err" : "");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { el.className = "toast"; }, 3200);
  }

  async function api(path, opts) {
    const res = await fetch(path, opts);
    let data = null;
    try { data = await res.json(); } catch (e) { /* ignore */ }
    if (!res.ok || (data && data.error)) {
      throw new Error((data && data.error) || `गड़बड़ी (${res.status})`);
    }
    return data;
  }

  /* ---------- config ---------- */
  async function loadConfig() {
    try {
      const cfg = await api(API_BASE + "/api/config");
      $("#disk").textContent = cfg.free ? `${cfg.free} खाली` : "—";
      $("#folder").textContent = cfg.out_dir || "";
      $("#folder").dataset.dir = cfg.out_dir || "";
      state.isPublic = !!cfg.public;
      if (state.isPublic) {
        const fc = $("#filesCard");
        if (fc) fc.classList.add("hidden");
        const foot = document.querySelector(".foot");
        if (foot) foot.innerHTML = "डाउनलोड ख़त्म होने पर <b>सेव</b> बटन से फ़ाइल आपके फ़ोन में सहेजें";
      }
    } catch (e) { /* ignore */ }
  }

  /* ---------- info ---------- */
  async function loadInfo() {
    const url = $("#url").value.trim();
    if (!url) { toast("पहले YouTube लिंक डालें", true); return; }
    const btn = $("#infoBtn");
    btn.disabled = true;
    btn.textContent = "जानकारी आ रही है...";
    try {
      const info = await api(API_BASE + "/api/info?url=" + encodeURIComponent(url));
      state.info = info;
      state.heights = info.heights || [];
      state.sizes = info.sizes || {};
      state.quality = pickDefaultQuality(state.heights);

      $("#thumb").src = info.thumbnail || "";
      $("#title").textContent = info.title || "वीडियो";
      const bits = [];
      if (info.uploader) bits.push(info.uploader);
      if (info.duration) bits.push(fmtDur(info.duration) + " लंबा");
      if (info.view_count) bits.push(new Intl.NumberFormat("hi-IN").format(info.view_count) + " व्यू");
      $("#meta").textContent = bits.join(" · ");
      $("#duration").textContent = info.duration ? fmtDur(info.duration) : "";
      $("#duration").classList.toggle("hidden", !info.duration);
      $("#infoCard").classList.remove("hidden");
      $("#dlPanel").classList.remove("hidden");

      renderQualities();
      setupClipDefaults();
      try { localStorage.setItem("ytdl_url", url); } catch (e) { /* ignore */ }
    } catch (e) {
      toast(e.message || "जानकारी नहीं आई", true);
    } finally {
      btn.disabled = false;
      btn.textContent = "जानकारी लाओ";
    }
  }

  function pickDefaultQuality(heights) {
    if (!heights || !heights.length) return 0;
    for (const pref of [720, 480, 1080, 360]) {
      if (heights.includes(pref)) return pref;
    }
    return heights[0];
  }

  function renderQualities() {
    const make = (el) => {
      if (!el) return;
      const items = [];
      items.push({ q: 0, label: "बेस्ट" });
      for (const h of state.heights) {
        items.push({ q: h, label: h + "p", size: state.sizes[String(h)] });
      }
      el.innerHTML = "";
      for (const it of items) {
        const b = document.createElement("button");
        b.type = "button";
        b.className = "chip" + (state.quality === it.q ? " active" : "");
        b.innerHTML = esc(it.label) + (it.size ? `<small>~${fmtMB(it.size)}</small>` : "");
        b.onclick = () => { state.quality = it.q; renderQualities(); };
        el.appendChild(b);
      }
    };
    make($("#qualities"));
    make($("#qualitiesClip"));
  }

  /* ---------- clip ---------- */
  function setupClipDefaults() {
    const dur = (state.info && state.info.duration) || 0;
    const startEl = $("#start");
    const endEl = $("#end");
    if (!startEl.value) startEl.value = "00:00";
    if (!endEl.value) endEl.value = fmtDur(dur ? Math.min(dur, 60) : 60);
    updateClipLen();
  }

  function updateClipLen() {
    const st = parseTime($("#start").value);
    const en = parseTime($("#end").value);
    const el = $("#clipLen");
    if (st == null || en == null) { el.textContent = "समय 00:30 या 1:30 जैसे लिखें"; return; }
    if (en <= st) { el.textContent = "अंत का समय शुरुआत से बड़ा हो"; return; }
    const dur = state.info && state.info.duration;
    if (dur && en > dur + 1) {
      el.textContent = `वीडियो सिर्फ़ ${fmtDur(dur)} लंबा है — अंत कम करें`;
      return;
    }
    el.textContent = `क्लिप लंबाई: ${fmtDur(en - st)}`;
  }

  function renderQuick() {
    const el = $("#quick");
    const presets = [
      { label: "30 सेकंड", sec: 30 },
      { label: "1 मिनट", sec: 60 },
      { label: "2 मिनट", sec: 120 },
      { label: "5 मिनट", sec: 300 },
    ];
    el.innerHTML = "";
    for (const p of presets) {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "chip";
      b.textContent = p.label;
      b.onclick = () => {
        const st = parseTime($("#start").value) || 0;
        let en = st + p.sec;
        const dur = state.info && state.info.duration;
        if (dur) en = Math.min(en, dur);
        $("#end").value = fmtDur(en);
        updateClipLen();
      };
      el.appendChild(b);
    }
    const full = document.createElement("button");
    full.type = "button";
    full.className = "chip";
    full.textContent = "पूरा वीडियो";
    full.onclick = () => {
      const dur = state.info && state.info.duration;
      if (dur) { $("#end").value = fmtDur(dur); updateClipLen(); }
    };
    el.appendChild(full);
  }

  /* ---------- downloads ---------- */
  async function startDownload(mode) {
    if (!state.info) { toast("पहले जानकारी लाओ", true); return; }
    const payload = {
      url: $("#url").value.trim(),
      mode,
      quality: state.quality,
      title: state.info.title,
      thumbnail: state.info.thumbnail,
      video_id: state.info.id,
    };
    if (mode === "clip") {
      const st = parseTime($("#start").value);
      const en = parseTime($("#end").value);
      if (st == null || en == null) { toast("शुरुआत और अंत का समय डालें", true); return; }
      if (en <= st) { toast("अंत का समय शुरुआत से बड़ा हो", true); return; }
      if (en - st < 1) { toast("क्लिप कम से कम 1 सेकंड की हो", true); return; }
      payload.start = st;
      payload.end = en;
      payload.audio_only = $("#clipAudio").checked;
    }
    try {
      await api(API_BASE + "/api/download", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      toast("डाउनलोड शुरू हो गया");
      state.filesDirty = true;
      refreshJobs(true);
      document.querySelector("#jobs").scrollIntoView({ behavior: "smooth", block: "nearest" });
    } catch (e) {
      toast(e.message || "डाउनलोड शुरू नहीं हुआ", true);
    }
  }

  function statusText(job) {
    if (job.status === "done") return "तैयार · " + job.size;
    if (job.status === "error") return job.error || "गड़बड़ी";
    if (job.status === "cancelled") return "रद्द किया गया";
    const p = job.percent ? `${Math.round(job.percent)}%` : "";
    const bits = [job.stage || "कतार में", p];
    if (job.speed) bits.push(job.speed);
    if (job.eta) bits.push("बाकी " + job.eta);
    return bits.filter(Boolean).join(" · ");
  }

  function renderJobs(jobs) {
    const box = $("#jobs");
    if (!jobs.length) {
      box.innerHTML = '<p class="muted empty">अभी कोई डाउनलोड नहीं</p>';
      return;
    }
    box.innerHTML = "";
    for (const job of jobs) {
      const card = document.createElement("div");
      card.className = "job";
      const pct = job.status === "done" ? 100 : Math.min(100, Math.max(0, job.percent || 0));
      const running = !["done", "error", "cancelled"].includes(job.status);
      const busy = running && pct < 1;
      const barClass = job.status === "done" ? "bar done" : busy ? "bar busy" : "bar";
      const thumb = job.thumbnail
        ? `<img class="job-thumb" src="${esc(job.thumbnail)}" alt="">`
        : `<div class="job-thumb"></div>`;
      const metaBits = [];
      if (job.mode === "clip") metaBits.push("क्लिप" + (job.clip ? " " + job.clip : ""));
      else if (job.mode === "audio") metaBits.push("MP3");
      else metaBits.push(job.quality ? job.quality + "p" : "बेस्ट");
      if (job.status === "done" && job.file_name) metaBits.push(job.file_name);

      let actions = "";
      if (job.status === "done" && job.file_name) {
        const name = encodeURIComponent(job.file_name);
        actions += `<a class="btn mini ghost" href="${API_BASE}/api/file?name=${name}" target="_blank" rel="noopener">खोलें</a>`;
        actions += `<a class="btn mini ghost" href="${API_BASE}/api/file?name=${name}&dl=1">सेव</a>`;
        if (!state.isPublic) {
          actions += `<button class="btn mini danger" data-del="${esc(job.file_name)}">हटाएँ</button>`;
        }
      } else if (job.status === "error" || job.status === "cancelled") {
        if (!state.isPublic) {
          actions += `<button class="btn mini ghost" data-rm="${esc(job.id)}">हटाएँ</button>`;
        }
      } else {
        actions += `<button class="btn mini danger" data-cancel="${esc(job.id)}">रद्द करें</button>`;
      }

      card.innerHTML = `
        <div class="job-head">
          ${thumb}
          <div style="flex:1;min-width:0">
            <div class="job-title">${esc(job.title)}</div>
            <div class="job-meta">${metaBits.map(esc).join('<span class="dot">·</span>')}</div>
          </div>
        </div>
        <div class="${barClass}"><i style="width:${pct}%"></i></div>
        <div class="job-foot">
          <span class="job-status${job.status === "error" ? " err" : ""}">${esc(statusText(job))}</span>
          <span class="job-actions">${actions}</span>
        </div>`;
      box.appendChild(card);
    }
  }

  async function refreshJobs(force) {
    try {
      const data = await api(API_BASE + "/api/jobs");
      const sig = JSON.stringify(data.jobs);
      if (force || sig !== state.jobSig) {
        state.jobSig = sig;
        renderJobs(data.jobs);
        if (data.jobs.some((j) => j.status === "done")) state.filesDirty = true;
      }
    } catch (e) { /* ignore */ }
  }

  /* ---------- saved files ---------- */
  async function refreshFiles(force) {
    if (state.isPublic) return;
    try {
      const data = await api(API_BASE + "/api/files");
      const sig = JSON.stringify(data.files);
      if (!force && !state.filesDirty && sig === state.fileSig) return;
      state.fileSig = sig;
      state.filesDirty = false;
      if (data.out_dir) $("#folder").textContent = data.out_dir;
      const box = $("#files");
      if (!data.files.length) {
        box.innerHTML = '<p class="muted empty">अभी कोई फ़ाइल नहीं</p>';
        return;
      }
      box.innerHTML = "";
      for (const f of data.files) {
        const isAudio = /\.(mp3|m4a|opus)$/i.test(f.name);
        const row = document.createElement("div");
        row.className = "file";
        row.innerHTML = `
          <div class="file-ico${isAudio ? " audio" : ""}">${esc(f.ext)}</div>
          <div class="file-body">
            <div class="file-name">${esc(f.name)}</div>
            <div class="file-sub">${esc(f.size)}</div>
          </div>
          <div class="file-actions">
            <a class="btn mini ghost" href="${API_BASE}/api/file?name=${encodeURIComponent(f.name)}" target="_blank" rel="noopener">खोलें</a>
            <button class="btn mini danger" data-del="${esc(f.name)}">हटाएँ</button>
          </div>`;
        box.appendChild(row);
      }
    } catch (e) { /* ignore */ }
  }

  async function deleteFile(name) {
    if (!confirm(`"${name}" हटाना है?`)) return;
    try {
      await api(API_BASE + "/api/delete", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name }),
      });
      toast("फ़ाइल हट गई");
      state.filesDirty = true;
      state.jobSig = "";
      refreshFiles(true);
      refreshJobs(true);
    } catch (e) {
      toast(e.message || "हटाई नहीं जा सकी", true);
    }
  }

  /* ---------- events ---------- */
  document.addEventListener("click", async (ev) => {
    const t = ev.target;
    if (!(t instanceof Element)) return;

    const del = t.closest("[data-del]");
    if (del) { deleteFile(del.dataset.del); return; }

    const cancel = t.closest("[data-cancel]");
    if (cancel) {
      try {
        await api(API_BASE + "/api/cancel", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ id: cancel.dataset.cancel }),
        });
        toast("रद्द किया जा रहा है");
        state.jobSig = "";
        refreshJobs(true);
      } catch (e) { toast(e.message, true); }
      return;
    }

    const rm = t.closest("[data-rm]");
    if (rm) {
      try {
        await api(API_BASE + "/api/job/remove", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ id: rm.dataset.rm }),
        });
        state.jobSig = "";
        refreshJobs(true);
      } catch (e) { /* ignore */ }
      return;
    }
  });

  $("#infoBtn").onclick = loadInfo;
  $("#url").addEventListener("keydown", (e) => { if (e.key === "Enter") loadInfo(); });

  $("#pasteBtn").onclick = async () => {
    try {
      const txt = await navigator.clipboard.readText();
      if (txt) { $("#url").value = txt.trim(); loadInfo(); return; }
    } catch (e) { /* fall through */ }
    try {
      const data = await api(API_BASE + "/api/clipboard");
      if (data.text) { $("#url").value = data.text.trim(); loadInfo(); }
      else toast("क्लिपबोर्ड खाली है", true);
    } catch (e) { toast("पेस्ट नहीं हो पाया — लिंक हाथ से डालें", true); }
  };

  document.querySelectorAll(".tab").forEach((tab) => {
    tab.onclick = () => {
      document.querySelectorAll(".tab").forEach((t) => t.classList.toggle("active", t === tab));
      state.mode = tab.dataset.mode;
      for (const m of ["video", "clip", "audio"]) {
        $("#panel-" + m).classList.toggle("hidden", m !== state.mode);
      }
      if (state.mode === "clip") { renderQuick(); updateClipLen(); }
    };
  });

  $("#dlVideo").onclick = () => startDownload("video");
  $("#dlClip").onclick = () => startDownload("clip");
  $("#dlAudio").onclick = () => startDownload("audio");
  $("#start").addEventListener("input", updateClipLen);
  $("#end").addEventListener("input", updateClipLen);
  $("#start").addEventListener("blur", () => {
    const v = parseTime($("#start").value);
    if (v != null) { $("#start").value = fmtDur(v); updateClipLen(); }
  });
  $("#end").addEventListener("blur", () => {
    const v = parseTime($("#end").value);
    if (v != null) { $("#end").value = fmtDur(v); updateClipLen(); }
  });
  $("#refresh").onclick = () => {
    state.jobSig = "";
    state.filesDirty = true;
    refreshJobs(true);
    refreshFiles(true);
    loadConfig();
  };

  /* ---------- boot ---------- */
  try {
    const key = new URLSearchParams(location.search).get("k");
    if (key) document.cookie = "ytk=" + encodeURIComponent(key) + "; path=/; max-age=2592000";
  } catch (e) { /* ignore */ }

  try {
    const last = localStorage.getItem("ytdl_url");
    if (last) $("#url").value = last;
  } catch (e) { /* ignore */ }

  loadConfig();
  refreshJobs(true);
  refreshFiles(true);
  setInterval(() => {
    if (document.hidden) return;
    refreshJobs(false);
    refreshFiles(false);
  }, 2000);
})();
