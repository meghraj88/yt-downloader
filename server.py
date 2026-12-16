#!/usr/bin/env python3
"""YT Downloader — local web app for YouTube videos, clips and MP3.

Uses yt-dlp + ffmpeg. No external Python packages (stdlib only).
"""

import json
import mimetypes
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs, quote

APP_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(APP_DIR, "static")

EMBEDDED = {'index.html': '<!doctype html>\n<html lang="hi">\n<head>\n<meta charset="utf-8">\n<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">\n<meta name="theme-color" content="#0b0e13">\n<title>YT डाउनलोडर — वीडियो, क्लिप, MP3</title>\n<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns=\'http://www.w3.org/2000/svg\' viewBox=\'0 0 64 64\'%3E%3Crect width=\'64\' height=\'64\' rx=\'16\' fill=\'%23ff2d2d\'/%3E%3Cpath d=\'M26 20l18 12-18 12z\' fill=\'white\'/%3E%3C/svg%3E">\n<link rel="stylesheet" href="/static/style.css">\n</head>\n<body>\n<div class="wrap">\n\n  <header class="top">\n    <div class="brand">\n      <div class="logo">▶</div>\n      <div>\n        <h1>YT डाउनलोडर</h1>\n        <p class="sub">वीडियो · क्लिप · MP3</p>\n      </div>\n    </div>\n    <div class="disk" id="disk" title="खाली जगह">—</div>\n  </header>\n\n  <main>\n    <section class="card input-card">\n      <label class="lbl" for="url">YouTube लिंक</label>\n      <div class="row">\n        <input id="url" type="url" inputmode="url" placeholder="https://youtube.com/watch?v=..." autocomplete="off" spellcheck="false">\n        <button id="pasteBtn" class="icon-btn" title="क्लिपबोर्ड से पेस्ट">📋</button>\n      </div>\n      <button id="infoBtn" class="btn primary">जानकारी लाओ</button>\n    </section>\n\n    <section id="infoCard" class="card info-card hidden">\n      <div class="thumb-wrap">\n        <img id="thumb" alt="थंबनेल" loading="lazy">\n        <span id="duration" class="badge"></span>\n      </div>\n      <h2 id="title"></h2>\n      <p id="meta" class="muted"></p>\n    </section>\n\n    <section id="dlPanel" class="card hidden">\n      <div class="tabs" role="tablist">\n        <button class="tab active" data-mode="video">वीडियो</button>\n        <button class="tab" data-mode="clip">क्लिप</button>\n        <button class="tab" data-mode="audio">MP3</button>\n      </div>\n\n      <div id="panel-video" class="panel">\n        <p class="lbl">क्वालिटी</p>\n        <div id="qualities" class="chips"></div>\n        <button id="dlVideo" class="btn primary big">वीडियो डाउनलोड करें</button>\n      </div>\n\n      <div id="panel-clip" class="panel hidden">\n        <div class="times">\n          <div>\n            <label class="lbl" for="start">शुरुआत</label>\n            <input id="start" class="time" inputmode="numeric" placeholder="00:30" autocomplete="off">\n          </div>\n          <div>\n            <label class="lbl" for="end">अंत</label>\n            <input id="end" class="time" inputmode="numeric" placeholder="01:00" autocomplete="off">\n          </div>\n        </div>\n        <div class="chips quick" id="quick"></div>\n        <p class="hint" id="clipLen">—</p>\n        <p class="lbl">क्वालिटी</p>\n        <div id="qualitiesClip" class="chips"></div>\n        <label class="switch-row">\n          <input type="checkbox" id="clipAudio">\n          <span class="switch"></span>\n          <span>सिर्फ़ आवाज़ (MP3)</span>\n        </label>\n        <button id="dlClip" class="btn primary big">क्लिप डाउनलोड करें</button>\n      </div>\n\n      <div id="panel-audio" class="panel hidden">\n        <p class="muted">पूरा वीडियो MP3 में सेव होगा (बेस्ट क्वालिटी)।</p>\n        <button id="dlAudio" class="btn primary big">MP3 डाउनलोड करें</button>\n      </div>\n    </section>\n\n    <section class="card">\n      <div class="sect-head">\n        <h3>डाउनलोड</h3>\n        <button id="refresh" class="icon-btn small" title="रिफ़्रेश">⟳</button>\n      </div>\n      <div id="jobs" class="jobs">\n        <p class="muted empty">अभी कोई डाउनलोड नहीं</p>\n      </div>\n    </section>\n\n    <section class="card" id="filesCard">\n      <div class="sect-head">\n        <h3>सेव फ़ाइलें</h3>\n        <span id="folder" class="muted path"></span>\n      </div>\n      <div id="files" class="files">\n        <p class="muted empty">—</p>\n      </div>\n    </section>\n  </main>\n\n  <footer class="foot">फ़ाइलें फ़ोन के <b>Download/YTDownloader</b> फ़ोल्डर में सेव होती हैं</footer>\n</div>\n\n<div id="toast" class="toast"></div>\n<script src="/static/app.js"></script>\n</body>\n</html>\n', 'style.css': ':root {\n  --bg: #0b0e13;\n  --bg2: #10151d;\n  --card: rgba(255, 255, 255, .045);\n  --card-border: rgba(255, 255, 255, .08);\n  --text: #f2f5f9;\n  --muted: #93a0b4;\n  --accent: #ff3838;\n  --accent2: #ff7a18;\n  --ok: #22c55e;\n  --danger: #ff4d4f;\n  --radius: 18px;\n  --shadow: 0 10px 30px rgba(0, 0, 0, .35);\n}\n\n* { box-sizing: border-box; -webkit-tap-highlight-color: transparent; }\n\nhtml, body {\n  margin: 0;\n  padding: 0;\n  background:\n    radial-gradient(1100px 600px at 85% -10%, rgba(255, 56, 56, .16), transparent 60%),\n    radial-gradient(900px 500px at -10% 0%, rgba(255, 122, 24, .10), transparent 55%),\n    var(--bg);\n  color: var(--text);\n  min-height: 100%;\n  font-family: system-ui, -apple-system, "Segoe UI", "Noto Sans Devanagari", "Noto Sans", sans-serif;\n  font-size: 16px;\n  line-height: 1.45;\n}\n\n.wrap {\n  max-width: 640px;\n  margin: 0 auto;\n  padding: 18px 16px 44px;\n  padding-top: calc(18px + env(safe-area-inset-top));\n}\n\n/* ---------- header ---------- */\n.top {\n  display: flex;\n  align-items: center;\n  justify-content: space-between;\n  gap: 10px;\n  margin-bottom: 16px;\n}\n.brand { display: flex; align-items: center; gap: 11px; min-width: 0; }\n.logo {\n  width: 42px; height: 42px; flex: none;\n  border-radius: 13px;\n  background: linear-gradient(145deg, var(--accent), var(--accent2));\n  display: grid; place-items: center;\n  font-size: 17px; color: #fff;\n  box-shadow: 0 6px 18px rgba(255, 56, 56, .35);\n}\n.brand h1 { font-size: 19px; margin: 0; letter-spacing: -.2px; }\n.brand .sub { margin: 0; font-size: 12px; color: var(--muted); }\n.disk {\n  font-size: 12px; color: var(--muted);\n  background: var(--card);\n  border: 1px solid var(--card-border);\n  padding: 6px 11px; border-radius: 999px;\n  white-space: nowrap;\n}\n\n/* ---------- cards ---------- */\n.card {\n  background: var(--card);\n  border: 1px solid var(--card-border);\n  border-radius: var(--radius);\n  padding: 16px;\n  margin-bottom: 14px;\n  box-shadow: var(--shadow);\n  backdrop-filter: blur(14px);\n}\n.hidden { display: none !important; }\n.muted { color: var(--muted); }\n.lbl {\n  display: block;\n  font-size: 12.5px;\n  color: var(--muted);\n  margin: 0 0 7px;\n  letter-spacing: .2px;\n}\nh2 { font-size: 16.5px; margin: 12px 2px 5px; line-height: 1.35; }\nh3 { font-size: 15px; margin: 0; }\n\n/* ---------- input ---------- */\n.row { display: flex; gap: 8px; }\n#url {\n  flex: 1;\n  min-width: 0;\n  background: rgba(0, 0, 0, .32);\n  border: 1px solid var(--card-border);\n  color: var(--text);\n  border-radius: 13px;\n  padding: 13px 14px;\n  font-size: 15px;\n  outline: none;\n  transition: border-color .15s;\n}\n#url:focus { border-color: rgba(255, 56, 56, .55); }\n.icon-btn {\n  flex: none;\n  width: 47px;\n  border: 1px solid var(--card-border);\n  background: rgba(0, 0, 0, .32);\n  color: var(--text);\n  border-radius: 13px;\n  font-size: 17px;\n  cursor: pointer;\n}\n.icon-btn.small { width: 38px; height: 34px; font-size: 15px; border-radius: 10px; }\n.icon-btn:active { transform: scale(.96); }\n\n/* ---------- buttons ---------- */\n.btn {\n  width: 100%;\n  border: 0;\n  border-radius: 13px;\n  padding: 13px 16px;\n  font-size: 15px;\n  font-weight: 600;\n  color: #fff;\n  background: #222a35;\n  cursor: pointer;\n  transition: transform .12s, filter .2s, opacity .2s;\n}\n.btn:active { transform: scale(.98); }\n.btn.primary {\n  margin-top: 12px;\n  background: linear-gradient(135deg, var(--accent), var(--accent2));\n  box-shadow: 0 8px 22px rgba(255, 56, 56, .28);\n}\n.btn.big { padding: 15px; font-size: 15.5px; }\n.btn[disabled] { opacity: .55; pointer-events: none; }\n.btn.ghost {\n  background: transparent;\n  border: 1px solid var(--card-border);\n  color: var(--text);\n}\n.btn.mini {\n  width: auto;\n  padding: 7px 12px;\n  font-size: 12.5px;\n  border-radius: 10px;\n  font-weight: 500;\n}\n.btn.danger { background: rgba(255, 77, 79, .14); color: #ff8f8f; }\n\n/* ---------- info ---------- */\n.thumb-wrap {\n  position: relative;\n  border-radius: 13px;\n  overflow: hidden;\n  background: #000;\n  aspect-ratio: 16 / 9;\n}\n.thumb-wrap img { width: 100%; height: 100%; object-fit: cover; display: block; }\n.badge {\n  position: absolute;\n  right: 8px; bottom: 8px;\n  background: rgba(0, 0, 0, .78);\n  padding: 3px 8px;\n  border-radius: 7px;\n  font-size: 12px;\n  font-variant-numeric: tabular-nums;\n}\n\n/* ---------- tabs ---------- */\n.tabs {\n  display: flex;\n  gap: 6px;\n  background: rgba(0, 0, 0, .3);\n  border-radius: 13px;\n  padding: 5px;\n  margin-bottom: 14px;\n}\n.tab {\n  flex: 1;\n  border: 0;\n  background: transparent;\n  color: var(--muted);\n  padding: 10px 6px;\n  border-radius: 10px;\n  font-size: 14px;\n  font-weight: 600;\n  cursor: pointer;\n  transition: background .18s, color .18s;\n}\n.tab.active { background: rgba(255, 56, 56, .16); color: #fff; }\n\n/* ---------- chips ---------- */\n.chips { display: flex; flex-wrap: wrap; gap: 7px; margin-bottom: 4px; }\n.chip {\n  border: 1px solid var(--card-border);\n  background: rgba(0, 0, 0, .26);\n  color: var(--text);\n  border-radius: 11px;\n  padding: 9px 13px;\n  font-size: 13.5px;\n  cursor: pointer;\n  transition: all .15s;\n  line-height: 1.2;\n}\n.chip small { display: block; color: var(--muted); font-size: 10.5px; margin-top: 2px; }\n.chip.active {\n  border-color: rgba(255, 56, 56, .8);\n  background: rgba(255, 56, 56, .17);\n}\n.chip:active { transform: scale(.97); }\n\n/* ---------- clip ---------- */\n.times { display: flex; gap: 10px; margin-bottom: 11px; }\n.times > div { flex: 1; }\ninput.time {\n  width: 100%;\n  background: rgba(0, 0, 0, .32);\n  border: 1px solid var(--card-border);\n  color: var(--text);\n  border-radius: 12px;\n  padding: 12px;\n  font-size: 16px;\n  font-variant-numeric: tabular-nums;\n  text-align: center;\n  outline: none;\n}\ninput.time:focus { border-color: rgba(255, 56, 56, .55); }\n.quick { margin-bottom: 9px; }\n.hint { font-size: 12.5px; color: var(--muted); margin: 2px 0 12px; }\n.switch-row {\n  display: flex;\n  align-items: center;\n  gap: 10px;\n  margin: 12px 2px 2px;\n  font-size: 14px;\n  cursor: pointer;\n  user-select: none;\n}\n.switch-row input { display: none; }\n.switch {\n  width: 42px; height: 24px;\n  border-radius: 99px;\n  background: #2a323d;\n  position: relative;\n  transition: background .18s;\n  flex: none;\n}\n.switch::after {\n  content: "";\n  position: absolute;\n  top: 3px; left: 3px;\n  width: 18px; height: 18px;\n  border-radius: 50%;\n  background: #fff;\n  transition: transform .18s;\n}\n.switch-row input:checked + .switch { background: var(--accent); }\n.switch-row input:checked + .switch::after { transform: translateX(18px); }\n\n/* ---------- jobs ---------- */\n.sect-head {\n  display: flex;\n  align-items: center;\n  justify-content: space-between;\n  gap: 8px;\n  margin-bottom: 12px;\n}\n.path {\n  font-size: 11px;\n  max-width: 55%;\n  overflow: hidden;\n  text-overflow: ellipsis;\n  white-space: nowrap;\n  direction: rtl;\n  text-align: left;\n}\n.empty { font-size: 13.5px; text-align: center; padding: 10px 0; margin: 0; }\n\n.job {\n  border: 1px solid var(--card-border);\n  background: rgba(0, 0, 0, .2);\n  border-radius: 14px;\n  padding: 12px;\n  margin-bottom: 9px;\n}\n.job:last-child { margin-bottom: 0; }\n.job-head { display: flex; gap: 10px; align-items: flex-start; }\n.job-thumb {\n  width: 64px; height: 38px;\n  border-radius: 8px;\n  object-fit: cover;\n  flex: none;\n  background: #111;\n}\n.job-title {\n  flex: 1;\n  min-width: 0;\n  font-size: 13.5px;\n  font-weight: 600;\n  display: -webkit-box;\n  -webkit-line-clamp: 2;\n  -webkit-box-orient: vertical;\n  overflow: hidden;\n  line-height: 1.3;\n}\n.job-meta { font-size: 11.5px; color: var(--muted); margin-top: 3px; display: flex; flex-wrap: wrap; gap: 6px; }\n.dot { opacity: .5; }\n\n.bar {\n  height: 6px;\n  border-radius: 99px;\n  background: rgba(255, 255, 255, .09);\n  overflow: hidden;\n  margin: 10px 0 6px;\n}\n.bar > i {\n  display: block;\n  height: 100%;\n  width: 0;\n  border-radius: 99px;\n  background: linear-gradient(90deg, var(--accent), var(--accent2));\n  transition: width .4s ease;\n}\n.bar.done > i { background: var(--ok); }\n.bar.busy > i {\n  width: 34% !important;\n  animation: busySlide 1.15s ease-in-out infinite;\n}\n@keyframes busySlide {\n  0% { margin-left: -34%; }\n  100% { margin-left: 100%; }\n}\n.job-foot { display: flex; align-items: center; justify-content: space-between; gap: 8px; }\n.job-status { font-size: 12px; color: var(--muted); }\n.job-status.err { color: #ff9a9a; }\n.job-actions { display: flex; gap: 6px; flex-wrap: wrap; justify-content: flex-end; }\n.job-actions .btn { margin: 0; }\n\n/* ---------- files ---------- */\n.file {\n  display: flex;\n  align-items: center;\n  gap: 10px;\n  padding: 10px 0;\n  border-bottom: 1px solid rgba(255, 255, 255, .055);\n}\n.file:last-child { border-bottom: 0; }\n.file-ico {\n  width: 34px; height: 34px;\n  flex: none;\n  border-radius: 9px;\n  display: grid; place-items: center;\n  font-size: 11px;\n  font-weight: 700;\n  letter-spacing: .3px;\n  background: rgba(255, 56, 56, .14);\n  color: #ff9c9c;\n  text-transform: uppercase;\n}\n.file-ico.audio { background: rgba(34, 197, 94, .14); color: #7ee2a3; }\n.file-body { flex: 1; min-width: 0; }\n.file-name {\n  font-size: 13px;\n  overflow: hidden;\n  text-overflow: ellipsis;\n  white-space: nowrap;\n}\n.file-sub { font-size: 11.5px; color: var(--muted); margin-top: 1px; }\n.file-actions { display: flex; gap: 6px; flex: none; }\n\n/* ---------- footer ---------- */\n.foot {\n  text-align: center;\n  font-size: 12px;\n  color: var(--muted);\n  margin-top: 22px;\n  line-height: 1.6;\n}\n\n/* ---------- toast ---------- */\n.toast {\n  position: fixed;\n  left: 50%;\n  bottom: 26px;\n  transform: translate(-50%, 20px);\n  max-width: 90vw;\n  background: #1c232d;\n  color: #fff;\n  border: 1px solid var(--card-border);\n  padding: 11px 16px;\n  border-radius: 12px;\n  font-size: 13.5px;\n  box-shadow: var(--shadow);\n  opacity: 0;\n  pointer-events: none;\n  transition: opacity .22s, transform .22s;\n  z-index: 50;\n  text-align: center;\n}\n.toast.show { opacity: 1; transform: translate(-50%, 0); }\n.toast.err { border-color: rgba(255, 77, 79, .5); }\n\n@media (max-width: 380px) {\n  .brand h1 { font-size: 17px; }\n  .disk { font-size: 11px; padding: 5px 9px; }\n  .chip { padding: 8px 11px; font-size: 12.5px; }\n}\n', 'app.js': '(() => {\n  "use strict";\n\n  const $ = (s) => document.querySelector(s);\n  const state = {\n    info: null,\n    mode: "video",\n    quality: 0,\n    heights: [],\n    sizes: {},\n    jobSig: "",\n    fileSig: "",\n    filesDirty: true,\n    isPublic: false,\n  };\n\n  /* ---------- helpers ---------- */\n  function esc(s) {\n    return String(s == null ? "" : s).replace(/[&<>"\']/g, (c) => ({\n      "&": "&amp;", "<": "&lt;", ">": "&gt;", \'"\': "&quot;", "\'": "&#39;",\n    }[c]));\n  }\n\n  function fmtDur(sec) {\n    sec = Math.max(0, Math.round(Number(sec) || 0));\n    const h = Math.floor(sec / 3600);\n    const m = Math.floor((sec % 3600) / 60);\n    const s = sec % 60;\n    const pad = (n) => String(n).padStart(2, "0");\n    return h ? `${h}:${pad(m)}:${pad(s)}` : `${m}:${pad(s)}`;\n  }\n\n  function fmtMB(bytes) {\n    if (!bytes) return "";\n    const mb = bytes / (1024 * 1024);\n    if (mb < 1) return `${Math.round(bytes / 1024)} KB`;\n    return mb >= 1024 ? `${(mb / 1024).toFixed(1)} GB` : `${Math.round(mb)} MB`;\n  }\n\n  function parseTime(str) {\n    if (str == null) return null;\n    const s = String(str).trim().replace(",", ".");\n    if (!s) return null;\n    const p = s.split(":");\n    if (p.length > 3) return null;\n    let sec = 0;\n    for (const part of p) {\n      if (part === "" || isNaN(Number(part))) return null;\n      sec = sec * 60 + Number(part);\n    }\n    return sec >= 0 ? sec : null;\n  }\n\n  let toastTimer;\n  function toast(msg, isErr) {\n    const el = $("#toast");\n    el.textContent = msg;\n    el.className = "toast show" + (isErr ? " err" : "");\n    clearTimeout(toastTimer);\n    toastTimer = setTimeout(() => { el.className = "toast"; }, 3200);\n  }\n\n  async function api(path, opts) {\n    const res = await fetch(path, opts);\n    let data = null;\n    try { data = await res.json(); } catch (e) { /* ignore */ }\n    if (!res.ok || (data && data.error)) {\n      throw new Error((data && data.error) || `गड़बड़ी (${res.status})`);\n    }\n    return data;\n  }\n\n  /* ---------- config ---------- */\n  async function loadConfig() {\n    try {\n      const cfg = await api("/api/config");\n      $("#disk").textContent = cfg.free ? `${cfg.free} खाली` : "—";\n      $("#folder").textContent = cfg.out_dir || "";\n      $("#folder").dataset.dir = cfg.out_dir || "";\n      state.isPublic = !!cfg.public;\n      if (state.isPublic) {\n        const fc = $("#filesCard");\n        if (fc) fc.classList.add("hidden");\n        const foot = document.querySelector(".foot");\n        if (foot) foot.innerHTML = "डाउनलोड ख़त्म होने पर <b>सेव</b> बटन से फ़ाइल आपके फ़ोन में सहेजें";\n      }\n    } catch (e) { /* ignore */ }\n  }\n\n  /* ---------- info ---------- */\n  async function loadInfo() {\n    const url = $("#url").value.trim();\n    if (!url) { toast("पहले YouTube लिंक डालें", true); return; }\n    const btn = $("#infoBtn");\n    btn.disabled = true;\n    btn.textContent = "जानकारी आ रही है...";\n    try {\n      const info = await api("/api/info?url=" + encodeURIComponent(url));\n      state.info = info;\n      state.heights = info.heights || [];\n      state.sizes = info.sizes || {};\n      state.quality = pickDefaultQuality(state.heights);\n\n      $("#thumb").src = info.thumbnail || "";\n      $("#title").textContent = info.title || "वीडियो";\n      const bits = [];\n      if (info.uploader) bits.push(info.uploader);\n      if (info.duration) bits.push(fmtDur(info.duration) + " लंबा");\n      if (info.view_count) bits.push(new Intl.NumberFormat("hi-IN").format(info.view_count) + " व्यू");\n      $("#meta").textContent = bits.join(" · ");\n      $("#duration").textContent = info.duration ? fmtDur(info.duration) : "";\n      $("#duration").classList.toggle("hidden", !info.duration);\n      $("#infoCard").classList.remove("hidden");\n      $("#dlPanel").classList.remove("hidden");\n\n      renderQualities();\n      setupClipDefaults();\n      try { localStorage.setItem("ytdl_url", url); } catch (e) { /* ignore */ }\n    } catch (e) {\n      toast(e.message || "जानकारी नहीं आई", true);\n    } finally {\n      btn.disabled = false;\n      btn.textContent = "जानकारी लाओ";\n    }\n  }\n\n  function pickDefaultQuality(heights) {\n    if (!heights || !heights.length) return 0;\n    for (const pref of [720, 480, 1080, 360]) {\n      if (heights.includes(pref)) return pref;\n    }\n    return heights[0];\n  }\n\n  function renderQualities() {\n    const make = (el) => {\n      if (!el) return;\n      const items = [];\n      items.push({ q: 0, label: "बेस्ट" });\n      for (const h of state.heights) {\n        items.push({ q: h, label: h + "p", size: state.sizes[String(h)] });\n      }\n      el.innerHTML = "";\n      for (const it of items) {\n        const b = document.createElement("button");\n        b.type = "button";\n        b.className = "chip" + (state.quality === it.q ? " active" : "");\n        b.innerHTML = esc(it.label) + (it.size ? `<small>~${fmtMB(it.size)}</small>` : "");\n        b.onclick = () => { state.quality = it.q; renderQualities(); };\n        el.appendChild(b);\n      }\n    };\n    make($("#qualities"));\n    make($("#qualitiesClip"));\n  }\n\n  /* ---------- clip ---------- */\n  function setupClipDefaults() {\n    const dur = (state.info && state.info.duration) || 0;\n    const startEl = $("#start");\n    const endEl = $("#end");\n    if (!startEl.value) startEl.value = "00:00";\n    if (!endEl.value) endEl.value = fmtDur(dur ? Math.min(dur, 60) : 60);\n    updateClipLen();\n  }\n\n  function updateClipLen() {\n    const st = parseTime($("#start").value);\n    const en = parseTime($("#end").value);\n    const el = $("#clipLen");\n    if (st == null || en == null) { el.textContent = "समय 00:30 या 1:30 जैसे लिखें"; return; }\n    if (en <= st) { el.textContent = "अंत का समय शुरुआत से बड़ा हो"; return; }\n    const dur = state.info && state.info.duration;\n    if (dur && en > dur + 1) {\n      el.textContent = `वीडियो सिर्फ़ ${fmtDur(dur)} लंबा है — अंत कम करें`;\n      return;\n    }\n    el.textContent = `क्लिप लंबाई: ${fmtDur(en - st)}`;\n  }\n\n  function renderQuick() {\n    const el = $("#quick");\n    const presets = [\n      { label: "30 सेकंड", sec: 30 },\n      { label: "1 मिनट", sec: 60 },\n      { label: "2 मिनट", sec: 120 },\n      { label: "5 मिनट", sec: 300 },\n    ];\n    el.innerHTML = "";\n    for (const p of presets) {\n      const b = document.createElement("button");\n      b.type = "button";\n      b.className = "chip";\n      b.textContent = p.label;\n      b.onclick = () => {\n        const st = parseTime($("#start").value) || 0;\n        let en = st + p.sec;\n        const dur = state.info && state.info.duration;\n        if (dur) en = Math.min(en, dur);\n        $("#end").value = fmtDur(en);\n        updateClipLen();\n      };\n      el.appendChild(b);\n    }\n    const full = document.createElement("button");\n    full.type = "button";\n    full.className = "chip";\n    full.textContent = "पूरा वीडियो";\n    full.onclick = () => {\n      const dur = state.info && state.info.duration;\n      if (dur) { $("#end").value = fmtDur(dur); updateClipLen(); }\n    };\n    el.appendChild(full);\n  }\n\n  /* ---------- downloads ---------- */\n  async function startDownload(mode) {\n    if (!state.info) { toast("पहले जानकारी लाओ", true); return; }\n    const payload = {\n      url: $("#url").value.trim(),\n      mode,\n      quality: state.quality,\n      title: state.info.title,\n      thumbnail: state.info.thumbnail,\n      video_id: state.info.id,\n    };\n    if (mode === "clip") {\n      const st = parseTime($("#start").value);\n      const en = parseTime($("#end").value);\n      if (st == null || en == null) { toast("शुरुआत और अंत का समय डालें", true); return; }\n      if (en <= st) { toast("अंत का समय शुरुआत से बड़ा हो", true); return; }\n      if (en - st < 1) { toast("क्लिप कम से कम 1 सेकंड की हो", true); return; }\n      payload.start = st;\n      payload.end = en;\n      payload.audio_only = $("#clipAudio").checked;\n    }\n    try {\n      await api("/api/download", {\n        method: "POST",\n        headers: { "Content-Type": "application/json" },\n        body: JSON.stringify(payload),\n      });\n      toast("डाउनलोड शुरू हो गया");\n      state.filesDirty = true;\n      refreshJobs(true);\n      document.querySelector("#jobs").scrollIntoView({ behavior: "smooth", block: "nearest" });\n    } catch (e) {\n      toast(e.message || "डाउनलोड शुरू नहीं हुआ", true);\n    }\n  }\n\n  function statusText(job) {\n    if (job.status === "done") return "तैयार · " + job.size;\n    if (job.status === "error") return job.error || "गड़बड़ी";\n    if (job.status === "cancelled") return "रद्द किया गया";\n    const p = job.percent ? `${Math.round(job.percent)}%` : "";\n    const bits = [job.stage || "कतार में", p];\n    if (job.speed) bits.push(job.speed);\n    if (job.eta) bits.push("बाकी " + job.eta);\n    return bits.filter(Boolean).join(" · ");\n  }\n\n  function renderJobs(jobs) {\n    const box = $("#jobs");\n    if (!jobs.length) {\n      box.innerHTML = \'<p class="muted empty">अभी कोई डाउनलोड नहीं</p>\';\n      return;\n    }\n    box.innerHTML = "";\n    for (const job of jobs) {\n      const card = document.createElement("div");\n      card.className = "job";\n      const pct = job.status === "done" ? 100 : Math.min(100, Math.max(0, job.percent || 0));\n      const running = !["done", "error", "cancelled"].includes(job.status);\n      const busy = running && pct < 1;\n      const barClass = job.status === "done" ? "bar done" : busy ? "bar busy" : "bar";\n      const thumb = job.thumbnail\n        ? `<img class="job-thumb" src="${esc(job.thumbnail)}" alt="">`\n        : `<div class="job-thumb"></div>`;\n      const metaBits = [];\n      if (job.mode === "clip") metaBits.push("क्लिप" + (job.clip ? " " + job.clip : ""));\n      else if (job.mode === "audio") metaBits.push("MP3");\n      else metaBits.push(job.quality ? job.quality + "p" : "बेस्ट");\n      if (job.status === "done" && job.file_name) metaBits.push(job.file_name);\n\n      let actions = "";\n      if (job.status === "done" && job.file_name) {\n        const name = encodeURIComponent(job.file_name);\n        actions += `<a class="btn mini ghost" href="/api/file?name=${name}" target="_blank" rel="noopener">खोलें</a>`;\n        actions += `<a class="btn mini ghost" href="/api/file?name=${name}&dl=1">सेव</a>`;\n        if (!state.isPublic) {\n          actions += `<button class="btn mini danger" data-del="${esc(job.file_name)}">हटाएँ</button>`;\n        }\n      } else if (job.status === "error" || job.status === "cancelled") {\n        if (!state.isPublic) {\n          actions += `<button class="btn mini ghost" data-rm="${esc(job.id)}">हटाएँ</button>`;\n        }\n      } else {\n        actions += `<button class="btn mini danger" data-cancel="${esc(job.id)}">रद्द करें</button>`;\n      }\n\n      card.innerHTML = `\n        <div class="job-head">\n          ${thumb}\n          <div style="flex:1;min-width:0">\n            <div class="job-title">${esc(job.title)}</div>\n            <div class="job-meta">${metaBits.map(esc).join(\'<span class="dot">·</span>\')}</div>\n          </div>\n        </div>\n        <div class="${barClass}"><i style="width:${pct}%"></i></div>\n        <div class="job-foot">\n          <span class="job-status${job.status === "error" ? " err" : ""}">${esc(statusText(job))}</span>\n          <span class="job-actions">${actions}</span>\n        </div>`;\n      box.appendChild(card);\n    }\n  }\n\n  async function refreshJobs(force) {\n    try {\n      const data = await api("/api/jobs");\n      const sig = JSON.stringify(data.jobs);\n      if (force || sig !== state.jobSig) {\n        state.jobSig = sig;\n        renderJobs(data.jobs);\n        if (data.jobs.some((j) => j.status === "done")) state.filesDirty = true;\n      }\n    } catch (e) { /* ignore */ }\n  }\n\n  /* ---------- saved files ---------- */\n  async function refreshFiles(force) {\n    if (state.isPublic) return;\n    try {\n      const data = await api("/api/files");\n      const sig = JSON.stringify(data.files);\n      if (!force && !state.filesDirty && sig === state.fileSig) return;\n      state.fileSig = sig;\n      state.filesDirty = false;\n      if (data.out_dir) $("#folder").textContent = data.out_dir;\n      const box = $("#files");\n      if (!data.files.length) {\n        box.innerHTML = \'<p class="muted empty">अभी कोई फ़ाइल नहीं</p>\';\n        return;\n      }\n      box.innerHTML = "";\n      for (const f of data.files) {\n        const isAudio = /\\.(mp3|m4a|opus)$/i.test(f.name);\n        const row = document.createElement("div");\n        row.className = "file";\n        row.innerHTML = `\n          <div class="file-ico${isAudio ? " audio" : ""}">${esc(f.ext)}</div>\n          <div class="file-body">\n            <div class="file-name">${esc(f.name)}</div>\n            <div class="file-sub">${esc(f.size)}</div>\n          </div>\n          <div class="file-actions">\n            <a class="btn mini ghost" href="/api/file?name=${encodeURIComponent(f.name)}" target="_blank" rel="noopener">खोलें</a>\n            <button class="btn mini danger" data-del="${esc(f.name)}">हटाएँ</button>\n          </div>`;\n        box.appendChild(row);\n      }\n    } catch (e) { /* ignore */ }\n  }\n\n  async function deleteFile(name) {\n    if (!confirm(`"${name}" हटाना है?`)) return;\n    try {\n      await api("/api/delete", {\n        method: "POST",\n        headers: { "Content-Type": "application/json" },\n        body: JSON.stringify({ name }),\n      });\n      toast("फ़ाइल हट गई");\n      state.filesDirty = true;\n      state.jobSig = "";\n      refreshFiles(true);\n      refreshJobs(true);\n    } catch (e) {\n      toast(e.message || "हटाई नहीं जा सकी", true);\n    }\n  }\n\n  /* ---------- events ---------- */\n  document.addEventListener("click", async (ev) => {\n    const t = ev.target;\n    if (!(t instanceof Element)) return;\n\n    const del = t.closest("[data-del]");\n    if (del) { deleteFile(del.dataset.del); return; }\n\n    const cancel = t.closest("[data-cancel]");\n    if (cancel) {\n      try {\n        await api("/api/cancel", {\n          method: "POST",\n          headers: { "Content-Type": "application/json" },\n          body: JSON.stringify({ id: cancel.dataset.cancel }),\n        });\n        toast("रद्द किया जा रहा है");\n        state.jobSig = "";\n        refreshJobs(true);\n      } catch (e) { toast(e.message, true); }\n      return;\n    }\n\n    const rm = t.closest("[data-rm]");\n    if (rm) {\n      try {\n        await api("/api/job/remove", {\n          method: "POST",\n          headers: { "Content-Type": "application/json" },\n          body: JSON.stringify({ id: rm.dataset.rm }),\n        });\n        state.jobSig = "";\n        refreshJobs(true);\n      } catch (e) { /* ignore */ }\n      return;\n    }\n  });\n\n  $("#infoBtn").onclick = loadInfo;\n  $("#url").addEventListener("keydown", (e) => { if (e.key === "Enter") loadInfo(); });\n\n  $("#pasteBtn").onclick = async () => {\n    try {\n      const txt = await navigator.clipboard.readText();\n      if (txt) { $("#url").value = txt.trim(); loadInfo(); return; }\n    } catch (e) { /* fall through */ }\n    try {\n      const data = await api("/api/clipboard");\n      if (data.text) { $("#url").value = data.text.trim(); loadInfo(); }\n      else toast("क्लिपबोर्ड खाली है", true);\n    } catch (e) { toast("पेस्ट नहीं हो पाया — लिंक हाथ से डालें", true); }\n  };\n\n  document.querySelectorAll(".tab").forEach((tab) => {\n    tab.onclick = () => {\n      document.querySelectorAll(".tab").forEach((t) => t.classList.toggle("active", t === tab));\n      state.mode = tab.dataset.mode;\n      for (const m of ["video", "clip", "audio"]) {\n        $("#panel-" + m).classList.toggle("hidden", m !== state.mode);\n      }\n      if (state.mode === "clip") { renderQuick(); updateClipLen(); }\n    };\n  });\n\n  $("#dlVideo").onclick = () => startDownload("video");\n  $("#dlClip").onclick = () => startDownload("clip");\n  $("#dlAudio").onclick = () => startDownload("audio");\n  $("#start").addEventListener("input", updateClipLen);\n  $("#end").addEventListener("input", updateClipLen);\n  $("#start").addEventListener("blur", () => {\n    const v = parseTime($("#start").value);\n    if (v != null) { $("#start").value = fmtDur(v); updateClipLen(); }\n  });\n  $("#end").addEventListener("blur", () => {\n    const v = parseTime($("#end").value);\n    if (v != null) { $("#end").value = fmtDur(v); updateClipLen(); }\n  });\n  $("#refresh").onclick = () => {\n    state.jobSig = "";\n    state.filesDirty = true;\n    refreshJobs(true);\n    refreshFiles(true);\n    loadConfig();\n  };\n\n  /* ---------- boot ---------- */\n  try {\n    const key = new URLSearchParams(location.search).get("k");\n    if (key) document.cookie = "ytk=" + encodeURIComponent(key) + "; path=/; max-age=2592000";\n  } catch (e) { /* ignore */ }\n\n  try {\n    const last = localStorage.getItem("ytdl_url");\n    if (last) $("#url").value = last;\n  } catch (e) { /* ignore */ }\n\n  loadConfig();\n  refreshJobs(true);\n  refreshFiles(true);\n  setInterval(() => {\n    if (document.hidden) return;\n    refreshJobs(false);\n    refreshFiles(false);\n  }, 2000);\n})();\n'}
HOME = os.path.expanduser("~")
PORT = int(os.environ.get("YTDL_PORT", os.environ.get("PORT", "8777")))
HOST = os.environ.get("YTDL_HOST", "127.0.0.1")
ACCESS_KEY = os.environ.get("YTDL_KEY", "")
PUBLIC = os.environ.get("YTDL_PUBLIC", "0") == "1"

ANSI_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
FF_TIME_RE = re.compile(r"\btime=(\d+):(\d+):(\d+(?:\.\d+)?)")

ENV = dict(os.environ)
ENV["PATH"] = ":".join(
    [
        os.path.join(HOME, ".local", "bin"),
        os.path.join(os.environ.get("PREFIX", ""), "bin"),
        ENV.get("PATH", "/usr/bin:/bin"),
    ]
)


def _writable(path: str) -> bool:
    try:
        os.makedirs(path, exist_ok=True)
        test = os.path.join(path, ".write_test_%d" % os.getpid())
        with open(test, "w") as f:
            f.write("ok")
        os.remove(test)
        return True
    except Exception:
        return False


def pick_out_dir() -> str:
    candidates = [
        "/sdcard/Download/YTDownloader",
        os.path.join(HOME, "storage", "downloads", "YTDownloader"),
        os.path.join(HOME, "yt-downloads"),
    ]
    for c in candidates:
        if _writable(c):
            return c
    return HOME


OUT_DIR = os.environ.get("YTDL_OUT") or pick_out_dir()


def find_ytdlp():
    for p in (
        shutil.which("yt-dlp"),
        os.path.join(HOME, ".local", "bin", "yt-dlp"),
        os.path.join(os.environ.get("PREFIX", ""), "bin", "yt-dlp"),
    ):
        if p and os.path.isfile(p) and os.access(p, os.X_OK):
            return [p]
    try:
        import yt_dlp  # noqa: F401

        return [sys.executable, "-m", "yt_dlp"]
    except Exception:
        return None


YTDLP = find_ytdlp()
YT_CLIENTS = os.environ.get("YTDL_CLIENTS", "tv,web_safari,mweb,web,default")
YT_EXTRACTOR_ARGS = "youtube:player_client=" + YT_CLIENTS
FFMPEG = shutil.which("ffmpeg")

JOBS = {}
JOBS_ORDER = []
JOBS_LOCK = threading.Lock()
SLOTS = threading.Semaphore(2)
INFO_CACHE = {}

STAGE_DOWNLOAD = "डाउनलोड हो रहा है"
STAGE_MERGE = "वीडियो और ऑडियो जोड़े जा रहे हैं"
STAGE_AUDIO = "MP3 बन रहा है"
STAGE_CUT = "क्लिप काटी जा रही है (सटीक कट)"
STAGE_FIX = "फ़ाइल तैयार की जा रही है"
STAGE_DONE = "तैयार"
STAGE_IMPORTLY = "Importly से डाउनलोड हो रहा है"
STAGE_IMPORTLY_FALLBACK = "YouTube ने रोका — Importly से लाया जा रहा है"
STAGE_IMPORTLY_QUEUE = "Importly में कतार में है"
STAGE_IMPORTLY_FILE = "Importly से फ़ाइल आ रही है"

# ---------- Importly fallback ----------
# When YouTube blocks yt-dlp (datacenter IPs on Render), the same link is imported
# through https://api.importly.io and the finished file is saved locally, so the
# rest of the app (/api/file, jobs, UI) works unchanged.
IMPORTLY_API = (os.environ.get("IMPORTLY_API_URL") or "https://api.importly.io").rstrip("/")
IMPORTLY_KEY_FILE = os.environ.get(
    "IMPORTLY_KEY_FILE", os.path.join(HOME, ".antigem_bridge", "importly.env")
)
IMPORTLY_POLL = float(os.environ.get("IMPORTLY_POLL") or 3)
IMPORTLY_TIMEOUT = float(os.environ.get("IMPORTLY_TIMEOUT") or 480)
# H.264/AAC plays on every phone; AV1/VP9 files are smaller but often won't play.
IMPORTLY_COMPAT = (os.environ.get("IMPORTLY_COMPAT_CODECS", "1") or "").lower() not in (
    "0",
    "false",
    "no",
)
IMPORTLY_QUALITIES = (144, 240, 360, 480, 720, 1080, 1440, 2160)
IMPORTLY_MAX_BEST = 1080  # cap "best" so a 4K import can't drain the balance


def detect_hosted():
    """True where yt-dlp is blocked anyway (Render, Docker) — Importly first there."""
    flag = (os.environ.get("YTDL_HOSTED") or "").strip()
    if flag:
        return flag.lower() not in ("0", "false", "no", "off")
    if os.path.exists("/.dockerenv"):
        return True
    if os.environ.get("RENDER") or os.environ.get("RENDER_EXTERNAL_URL"):
        return True
    try:
        return int(os.environ.get("PORT") or 0) == 10000
    except (TypeError, ValueError):
        return False


HOSTED = detect_hosted()

_IMPORTLY_KEY = None
_IMPORTLY_KEY_READ = False


def importly_key():
    """API key from env first (Render), then the phone's local env file. Never sent to the browser."""
    global _IMPORTLY_KEY, _IMPORTLY_KEY_READ
    if _IMPORTLY_KEY_READ:
        return _IMPORTLY_KEY
    _IMPORTLY_KEY_READ = True
    key = (os.environ.get("IMPORTLY_API_KEY") or "").strip()
    if not key:
        try:
            with open(IMPORTLY_KEY_FILE, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith("#") or "=" not in line:
                        continue
                    k, v = line.split("=", 1)
                    k = k.strip()
                    if k.startswith("export "):
                        k = k[7:].strip()
                    if k == "IMPORTLY_API_KEY":
                        key = v.strip().strip('"').strip("'")
                        break
        except Exception:
            key = ""
    _IMPORTLY_KEY = key
    return key


class _Cancelled(Exception):
    pass


def _importly_call(method, path, payload=None, extra_headers=None, timeout=60):
    """One JSON call to Importly; raises RuntimeError with a Hindi message on failure."""
    key = importly_key()
    if not key:
        raise RuntimeError("Importly key सेट नहीं है")
    url = path if path.startswith("http") else IMPORTLY_API + path
    data = None
    headers = {
        "Authorization": "Bearer " + key,
        "Accept": "application/json",
        "User-Agent": "yt-downloader/1.0",
    }
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    for k, v in (extra_headers or {}).items():
        headers[k] = v
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
    except urllib.error.HTTPError as e:
        body = ""
        try:
            body = e.read().decode("utf-8", "replace")
        except Exception:
            pass
        msg = code = ""
        retry = None
        try:
            err = json.loads(body)
            msg = err.get("error") or err.get("message") or ""
            code = err.get("code") or ""
            retry = err.get("retryAfterSeconds")
        except Exception:
            pass
        if e.code == 402 or code == "INSUFFICIENT_BALANCE":
            raise RuntimeError("Importly का बैलेंस कम है — %s" % (msg or "credits डालें"))
        if e.code == 429 or code == "RATE_LIMITED":
            raise RuntimeError(
                "Importly अभी व्यस्त है — %s सेकंड बाद फिर कोशिश करें" % (retry or 30)
            )
        raise RuntimeError("Importly गड़बड़ी (%d): %s" % (e.code, msg or code or body[:180]))
    except urllib.error.URLError as e:
        raise RuntimeError("Importly से जुड़ नहीं पाए: %s" % (e.reason,))
    except TimeoutError:
        raise RuntimeError("Importly का जवाब नहीं आया")
    try:
        return json.loads(raw.decode("utf-8", "replace"))
    except Exception:
        raise RuntimeError("Importly का जवाब समझ नहीं आया")


def importly_payload(job):
    """Map the app's video/clip/mp3 modes onto Importly's /import options."""
    payload = {"url": job["url"]}
    audio_only = job["mode"] == "audio" or (job["mode"] == "clip" and job.get("audio_only"))
    if audio_only:
        payload["includeVideo"] = False
        payload["audioFormat"] = "mp3"
        payload["audioQuality"] = "best"
    else:
        q = job.get("quality") or 0
        if q not in IMPORTLY_QUALITIES or q > IMPORTLY_MAX_BEST:
            q = IMPORTLY_MAX_BEST
        payload["videoQuality"] = "%dp" % q
        if IMPORTLY_COMPAT:
            payload["compatibleCodecs"] = True
    if job["mode"] == "clip":
        payload["clip"] = {
            "start": round(float(job.get("start") or 0), 3),
            "end": round(float(job.get("end") or 0), 3),
        }
    return payload


def importly_wait(job_id, job, label=STAGE_IMPORTLY_QUEUE):
    """Poll an import until it finishes and return its result dict."""
    deadline = time.time() + IMPORTLY_TIMEOUT
    started = time.time()
    while True:
        if job.get("cancelled"):
            raise _Cancelled()
        left = deadline - time.time()
        if left <= 0:
            raise RuntimeError("Importly ने %d मिनट में फ़ाइल नहीं दी" % (IMPORTLY_TIMEOUT // 60))
        time.sleep(min(IMPORTLY_POLL, max(0.5, left)))
        body = _importly_call("GET", "/import/status?id=" + quote(job_id))
        data = body.get("data") or {}
        status = data.get("status") or ""
        if status == "completed":
            result = data.get("result") or {}
            if not result.get("mediaUrl"):
                raise RuntimeError("Importly ने फ़ाइल का लिंक नहीं दिया")
            return result
        if status == "failed":
            raise RuntimeError(
                "Importly: %s" % (data.get("message") or data.get("code") or "डाउनलोड नहीं हुआ")
            )
        job["stage"] = "%s (%ds)" % (label, int(time.time() - started))


def _safe_name(text, limit=90):
    text = re.sub(r"\s+", " ", str(text or "")).strip()
    for ch, rep in (
        ("/", "⧸"),
        ("\\", "⧹"),
        (":", "："),
        ("*", "＊"),
        ("?", "？"),
        ('"', "＂"),
        ("<", "＜"),
        (">", "＞"),
        ("|", "｜"),
    ):
        text = text.replace(ch, rep)
    text = text.replace("\x00", "").strip(" .")
    return text[:limit] or "video"


def importly_filename(job, result):
    """Build a local name like the yt-dlp ones, so clips and re-downloads don't collide."""
    name = result.get("filename") or ""
    ext = os.path.splitext(name)[1].lower().lstrip(".")
    mime = (result.get("mimeType") or "").lower()
    if ext not in ("mp4", "mp3", "webm", "mkv", "m4a", "mov", "opus", "wav", "flac"):
        ext = "mp3" if mime.startswith("audio/") else ("mp4" if mime.startswith("video/") else "")
    if not ext:
        audio_only = job["mode"] == "audio" or job.get("audio_only")
        ext = "mp3" if audio_only else "mp4"
    base = _safe_name(job.get("title") or result.get("title") or "video", 80)
    vid = _safe_name(job.get("video_id") or "", 24)
    if vid:
        base += " [%s]" % vid
    if job["mode"] == "clip":
        base += " [clip %s-%s]" % (human_ts(job.get("start")), human_ts(job.get("end")))
    return base + "." + ext


def _unique_path(name):
    base, ext = os.path.splitext(name)
    path = os.path.join(OUT_DIR, name)
    n = 2
    while os.path.exists(path):
        path = os.path.join(OUT_DIR, "%s (%d)%s" % (base, n, ext))
        n += 1
    return path


def importly_fetch(media_url, path, job):
    """Download Importly's signed file into path, reporting progress to the job."""
    tmp = path + ".part"
    req = urllib.request.Request(media_url, headers={"User-Agent": "yt-downloader/1.0"})
    try:
        resp = urllib.request.urlopen(req, timeout=90)
    except urllib.error.HTTPError as e:
        raise RuntimeError("Importly की फ़ाइल नहीं खुली (HTTP %d)" % e.code)
    except urllib.error.URLError as e:
        raise RuntimeError("Importly की फ़ाइल नहीं खुली: %s" % (e.reason,))
    total = 0
    try:
        total = int(resp.headers.get("Content-Length") or 0)
    except Exception:
        total = 0
    got = 0
    job["stage"] = STAGE_IMPORTLY_FILE
    job["percent"] = 0
    try:
        with open(tmp, "wb") as f:
            while True:
                if job.get("cancelled"):
                    raise _Cancelled()
                chunk = resp.read(256 * 1024)
                if not chunk:
                    break
                f.write(chunk)
                got += len(chunk)
                if total:
                    job["percent"] = min(99.0, got * 100.0 / total)
                    job["speed"] = "%s / %s" % (human_size(got), human_size(total))
                else:
                    job["speed"] = human_size(got)
    except _Cancelled:
        try:
            os.remove(tmp)
        except Exception:
            pass
        raise
    except Exception as e:  # noqa: BLE001
        try:
            os.remove(tmp)
        except Exception:
            pass
        raise RuntimeError("Importly की फ़ाइल डाउनलोड नहीं हुई: %s" % e)
    finally:
        try:
            resp.close()
        except Exception:
            pass
    if total and got < total:
        raise RuntimeError("Importly की फ़ाइल अधूरी आई (%s / %s)" % (human_size(got), human_size(total)))
    os.replace(tmp, path)
    return got


def _run_importly(job, fallback=False):
    """Run one job through Importly and save its file. Raises on failure."""
    label = STAGE_IMPORTLY_FALLBACK if fallback else STAGE_IMPORTLY
    job["stage"] = label
    job["percent"] = 0
    job["speed"] = ""
    job["eta"] = ""
    body = _importly_call(
        "POST", "/import", importly_payload(job), extra_headers={"Idempotency-Key": job["id"]}
    )
    data = body.get("data") or {}
    job_id = data.get("jobId")
    if not body.get("success") or not job_id:
        raise RuntimeError("Importly ने जॉब नहीं बनाई: %s" % (body.get("error") or "अज्ञात"))
    job["importly_id"] = job_id
    result = importly_wait(job_id, job, label=label)
    job["stage"] = STAGE_IMPORTLY_FILE
    path = _unique_path(importly_filename(job, result))
    size = importly_fetch(result["mediaUrl"], path, job)
    if not job.get("title") and result.get("title"):
        job["title"] = result["title"]
    job["file"] = path
    job["size"] = size
    job["percent"] = 100
    job["speed"] = ""
    job["eta"] = ""
    job["stage"] = STAGE_DONE
    job["status"] = "done"
    job["finished"] = time.time()
    job["cost"] = result.get("costInDollars")


def importly_info(url):
    """Video info from Importly's metadata endpoint, used when yt-dlp is blocked."""
    body = _importly_call("POST", "/metadata", {"url": url})
    data = body.get("data") or {}
    job_id = data.get("jobId")
    if not body.get("success") or not job_id:
        raise RuntimeError("Importly: %s" % (body.get("error") or "जानकारी नहीं मिली"))
    deadline = time.time() + 120
    result = None
    while time.time() < deadline:
        time.sleep(2)
        st = _importly_call("GET", "/metadata/status?id=" + quote(job_id))
        d = st.get("data") or {}
        if d.get("status") == "completed":
            result = d.get("result") or {}
            break
        if d.get("status") == "failed":
            raise RuntimeError("Importly: %s" % (d.get("message") or "जानकारी नहीं मिली"))
    if not result:
        raise RuntimeError("Importly से जानकारी में बहुत देर लगी")
    heights = {}
    sizes = {}
    for row in ((result.get("downloadOptions") or {}).get("video") or []):
        try:
            h = int(row.get("height") or 0)
        except (TypeError, ValueError):
            h = 0
        if not h:
            continue
        size = int(row.get("estimatedBytes") or 0)
        heights[h] = max(heights.get(h) or 0, size)
        if size:
            sizes[str(h)] = size
    return {
        "id": result.get("id") or "",
        "url": result.get("webpage_url") or url,
        "title": result.get("title") or result.get("fulltitle") or "वीडियो",
        "thumbnail": result.get("thumbnail") or "",
        "duration": result.get("duration") or 0,
        "uploader": result.get("uploader") or result.get("channel") or "",
        "view_count": result.get("view_count") or 0,
        "heights": sorted(heights.keys(), reverse=True),
        "sizes": sizes,
        "is_live": bool(result.get("is_live")),
        "source": "importly",
    }


def parse_time(value):
    if value is None:
        return None
    s = str(value).strip().replace(",", ".")
    if not s:
        return None
    parts = s.split(":")
    try:
        if len(parts) == 1:
            sec = float(parts[0])
        elif len(parts) == 2:
            sec = int(parts[0]) * 60 + float(parts[1])
        elif len(parts) == 3:
            sec = int(parts[0]) * 3600 + int(parts[1]) * 60 + float(parts[2])
        else:
            return None
    except ValueError:
        return None
    if sec < 0:
        return None
    return sec


def fmt_ts(sec: float) -> str:
    sec = max(0.0, float(sec))
    h = int(sec // 3600)
    m = int((sec % 3600) // 60)
    s = sec % 60
    if h:
        return "%02d:%02d:%06.3f" % (h, m, s)
    return "%02d:%06.3f" % (m, s)


def human_size(n):
    if not n:
        return ""
    try:
        n = float(n)
    except Exception:
        return ""
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return ("%.1f %s" % (n, unit)) if unit != "B" else "%d B" % n
        n /= 1024.0


def human_ts(sec) -> str:
    sec = int(round(float(sec or 0)))
    h, m, s = sec // 3600, (sec % 3600) // 60, sec % 60
    out = ""
    if h:
        out += "%dh" % h
    if m:
        out += "%dm" % m
    if s or not out:
        out += "%ds" % s
    return out


def public_job(job):
    return {
        "id": job["id"],
        "title": job.get("title") or job["url"],
        "thumbnail": job.get("thumbnail") or "",
        "mode": job["mode"],
        "quality": job.get("quality") or 0,
        "status": job["status"],
        "stage": job.get("stage") or "",
        "percent": round(job.get("percent") or 0, 1),
        "speed": job.get("speed") or "",
        "eta": job.get("eta") or "",
        "file": job.get("file") or "",
        "file_name": os.path.basename(job["file"]) if job.get("file") else "",
        "size": human_size(job.get("size")),
        "size_bytes": job.get("size") or 0,
        "error": job.get("error") or "",
        "created": job.get("created") or 0,
        "clip": job.get("clip_label") or "",
    }


def build_cmd(job):
    if job["mode"] == "clip":
        tag = "clip %s-%s" % (human_ts(job["start"]), human_ts(job["end"]))
        out_template = "%(title).60s [%(id)s] [" + tag + "].%(ext)s"
    else:
        out_template = "%(title).80s [%(id)s].%(ext)s"
    cmd = list(YTDLP)
    cmd += [
        "--no-playlist",
        "--newline",
        "--extractor-args",
        YT_EXTRACTOR_ARGS,
        "--no-warnings",
        "--no-mtime",
        "--trim-filenames",
        "110",
        "--progress-template",
        "download:@@P|%(progress._percent_str)s|%(progress._speed_str)s|%(progress._eta_str)s",
        "-P",
        OUT_DIR,
        "-o",
        out_template,
        "--concurrent-fragments",
        "4",
    ]
    mode = job["mode"]
    q = job.get("quality") or 0
    audio_only = mode == "audio" or (mode == "clip" and job.get("audio_only"))
    if audio_only:
        cmd += ["-f", "ba/b", "-x", "--audio-format", "mp3", "--audio-quality", "0"]
    else:
        if q:
            cmd += ["-f", "bv*[height<=%d]+ba/b[height<=%d]/b" % (q, q)]
        else:
            cmd += ["-f", "bv*+ba/b"]
        cmd += ["--merge-output-format", "mp4"]
    if mode == "clip":
        cmd += [
            "--download-sections",
            "*%s-%s" % (fmt_ts(job["start"]), fmt_ts(job["end"])),
            "--force-keyframes-at-cuts",
        ]
    cmd.append(job["url"])
    return cmd


def _find_output(job):
    best = None
    best_mtime = 0
    vid = job.get("video_id")
    for name in os.listdir(OUT_DIR):
        path = os.path.join(OUT_DIR, name)
        if not os.path.isfile(path):
            continue
        if name.endswith(".part") or name.endswith(".ytdl"):
            continue
        if vid and ("[%s]" % vid) not in name:
            continue
        mt = os.path.getmtime(path)
        if mt > best_mtime:
            best_mtime = mt
            best = path
    return best


def _cleanup_partials(job):
    vid = job.get("video_id")
    for name in os.listdir(OUT_DIR):
        if name.endswith(".part") or name.endswith(".ytdl") or name.endswith(".temp"):
            path = os.path.join(OUT_DIR, name)
            try:
                if vid is None or vid in name:
                    os.remove(path)
            except Exception:
                pass


def _run_ytdlp(job):
    """Download with yt-dlp. Returns "" on success/cancel, else the error text."""
    cmd = build_cmd(job)
    try:
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
            errors="replace",
            cwd=OUT_DIR,
            env=ENV,
        )
    except Exception as e:  # noqa: BLE001
        return "yt-dlp शुरू नहीं हो पाया: %s" % e
    job["proc"] = proc
    parts = []
    final_path = None
    last_error = ""
    clip_dur = (job.get("end") or 0) - (job.get("start") or 0)
    try:
        assert proc.stdout is not None
        while True:
            raw = proc.stdout.readline()
            if not raw:
                break
            line = ANSI_RE.sub("", raw).replace("\r", "").strip()
            if not line:
                continue
            if line.startswith("@@P|"):
                fields = line.split("|")
                if len(fields) >= 4:
                    pct_s = fields[1].replace("%", "").strip()
                    try:
                        pct = max(0.0, min(100.0, float(pct_s)))
                    except ValueError:
                        pct = 0.0
                    if not parts:
                        parts.append({"pct": 0.0})
                    parts[-1]["pct"] = pct
                    job["percent"] = sum(p["pct"] for p in parts) / len(parts)
                    job["speed"] = fields[2].strip()
                    job["eta"] = fields[3].strip()
                continue
            if line.startswith("[download] Destination:"):
                parts.append({"pct": 0.0})
                if len(parts) > 1:
                    parts[0]["pct"] = 100.0
                job["stage"] = STAGE_DOWNLOAD
                if not job["percent"]:
                    job["percent"] = 0
                continue
            if "[Merger] Merging formats into" in line:
                m = re.search(r'into "(.*)"', line)
                if m:
                    final_path = m.group(1)
                job["stage"] = STAGE_MERGE
                job["percent"] = max(job.get("percent") or 0, 100.0)
                continue
            if "[ExtractAudio] Destination:" in line:
                final_path = line.split("[ExtractAudio] Destination:", 1)[1].strip()
                job["stage"] = STAGE_AUDIO
                job["percent"] = max(job.get("percent") or 0, 100.0)
                continue
            m_time = FF_TIME_RE.search(line)
            if m_time and job["mode"] == "clip" and clip_dur > 0:
                t = (
                    int(m_time.group(1)) * 3600
                    + int(m_time.group(2)) * 60
                    + float(m_time.group(3))
                )
                job["percent"] = min(100.0, max(job.get("percent") or 0, t / clip_dur * 100))
                job["stage"] = STAGE_CUT
                continue
            if line.startswith("frame=") or "frame= " in line or line.startswith("size="):
                if job["mode"] == "clip":
                    job["stage"] = STAGE_CUT
                continue
            if line.startswith("[Fixup") or line.startswith("[VideoConvertor]"):
                job["stage"] = STAGE_FIX
                continue
            if line.startswith("ERROR:") or line.startswith("yt-dlp: error"):
                last_error = line
                continue
    except Exception as e:  # noqa: BLE001
        last_error = str(e)
    rc = proc.wait()
    job["proc"] = None
    job["speed"] = ""
    job["eta"] = ""
    if job.get("cancelled") or rc in (-9, -15, 130):
        job["status"] = "cancelled"
        job["stage"] = "रद्द किया गया"
        _cleanup_partials(job)
        return ""
    if rc != 0:
        return last_error or "yt-dlp बंद हो गया (कोड %d)" % rc
    path = final_path.strip() if final_path else None
    if path and not os.path.isabs(path):
        path = os.path.join(OUT_DIR, path)
    if not path or not os.path.exists(path):
        path = _find_output(job)
    if not path or not os.path.exists(path):
        return "फ़ाइल नहीं मिली"
    job["file"] = path
    try:
        job["size"] = os.path.getsize(path)
    except Exception:
        job["size"] = 0
    job["percent"] = 100
    job["stage"] = STAGE_DONE
    job["status"] = "done"
    job["finished"] = time.time()
    return ""


def _fail(job, message):
    job["status"] = "error"
    job["error"] = str(message) or "गड़बड़ी"
    job["stage"] = "गड़बड़ी"
    job["speed"] = ""
    job["eta"] = ""
    job["finished"] = time.time()


def _cancel(job):
    job["status"] = "cancelled"
    job["stage"] = "रद्द किया गया"
    job["speed"] = ""
    job["eta"] = ""
    _cleanup_partials(job)


def _try_importly(job):
    """Importly run for this job: True when the file is ready."""
    try:
        _run_importly(job)
        return True
    except _Cancelled:
        _cancel(job)
        return True
    except Exception as e:  # noqa: BLE001
        _fail(job, e)
        return True


def _run_job(job):
    with SLOTS:
        if job.get("cancelled"):
            job["status"] = "cancelled"
            return
        job["status"] = "running"
        job["stage"] = "शुरू हो रहा है"
        job["started"] = time.time()
        has_importly = bool(importly_key())
        if has_importly and HOSTED:
            # Datacenter IP: yt-dlp only wastes a minute before YouTube blocks it.
            _try_importly(job)
            return
        if not YTDLP:
            if has_importly:
                _try_importly(job)
            else:
                _fail(job, "yt-dlp नहीं मिला")
            return
        err = _run_ytdlp(job)
        if job["status"] in ("done", "cancelled") or not err:
            return
        if has_importly and not job.get("cancelled"):
            # Blocked or broken: same link through Importly, same job and file links.
            _cleanup_partials(job)
            job["percent"] = 0
            job["speed"] = ""
            job["eta"] = ""
            try:
                _run_importly(job, fallback=True)
            except _Cancelled:
                _cancel(job)
            except Exception as e:  # noqa: BLE001
                _fail(job, "%s · Importly: %s" % (err, e))
            return
        _fail(job, err)


def start_job(job):
    th = threading.Thread(target=_run_job, args=(job,), daemon=True)
    job["thread"] = th
    th.start()


def _ytdlp_info(url):
    if not YTDLP:
        raise RuntimeError("yt-dlp नहीं मिला")
    cmd = list(YTDLP) + [
        "-J",
        "--no-warnings",
        "--no-playlist",
        "--no-progress",
        "--extractor-args",
        YT_EXTRACTOR_ARGS,
        url,
    ]
    proc = subprocess.run(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=120,
        env=ENV,
    )
    if proc.returncode != 0:
        err = (proc.stderr or "").strip().splitlines()
        msg = err[-1] if err else "जानकारी नहीं आई"
        raise RuntimeError(msg.replace("ERROR: ", ""))
    data = json.loads(proc.stdout)
    if data.get("_type") == "playlist":
        entries = data.get("entries") or []
        if not entries:
            raise RuntimeError("प्लेलिस्ट खाली है")
        data = entries[0]
    heights = {}
    audio_size = 0
    for f in data.get("formats") or []:
        size = f.get("filesize") or f.get("filesize_approx") or 0
        if f.get("vcodec") and f.get("vcodec") != "none" and f.get("height"):
            h = int(f["height"])
            if h not in heights or (size and size > heights[h]):
                heights[h] = size
        elif (not f.get("vcodec") or f.get("vcodec") == "none") and f.get("acodec") not in (None, "none"):
            if size and size > audio_size:
                audio_size = size
    sizes = {}
    for h, vsize in heights.items():
        if vsize:
            sizes[str(h)] = int(vsize + (audio_size or 0))
    info = {
        "id": data.get("id") or "",
        "url": data.get("webpage_url") or url,
        "title": data.get("title") or "वीडियो",
        "thumbnail": data.get("thumbnail") or "",
        "duration": data.get("duration") or 0,
        "uploader": data.get("uploader") or data.get("channel") or "",
        "view_count": data.get("view_count") or 0,
        "heights": sorted(heights.keys(), reverse=True),
        "sizes": sizes,
        "is_live": bool(data.get("is_live")),
        "source": "ytdlp",
    }
    return info


def fetch_info(url):
    """yt-dlp first (Importly first on hosted), with the Importly metadata API as fallback."""
    cached = INFO_CACHE.get(url)
    if cached and time.time() - cached[0] < 600:
        return cached[1]
    has_importly = bool(importly_key())
    order = [_ytdlp_info, importly_info] if not (HOSTED and has_importly) else [importly_info, _ytdlp_info]
    errors = []
    for fn in order:
        if fn is importly_info and not has_importly:
            continue
        if fn is _ytdlp_info and not YTDLP:
            errors.append("yt-dlp नहीं मिला")
            continue
        try:
            info = fn(url)
            INFO_CACHE[url] = (time.time(), info)
            return info
        except subprocess.TimeoutExpired:
            errors.append("जानकारी लाने में बहुत देर हुई")
        except Exception as e:  # noqa: BLE001
            errors.append(str(e))
    raise RuntimeError(" · ".join(errors) or "जानकारी नहीं आई")


def list_files():
    items = []
    try:
        names = os.listdir(OUT_DIR)
    except Exception:
        return items
    for name in names:
        if name.startswith(".") or name.endswith((".part", ".ytdl", ".temp")):
            continue
        path = os.path.join(OUT_DIR, name)
        if not os.path.isfile(path):
            continue
        ext = os.path.splitext(name)[1].lower()
        if ext not in (".mp4", ".mp3", ".webm", ".mkv", ".m4a", ".mov", ".opus"):
            continue
        try:
            st = os.stat(path)
        except Exception:
            continue
        items.append(
            {
                "name": name,
                "size": human_size(st.st_size),
                "size_bytes": st.st_size,
                "mtime": st.st_mtime,
                "ext": ext.lstrip("."),
            }
        )
    items.sort(key=lambda x: x["mtime"], reverse=True)
    return items[:40]


def safe_path(name):
    base = os.path.basename(name)
    if not base or base.startswith("."):
        return None
    path = os.path.join(OUT_DIR, base)
    if not os.path.isfile(path):
        return None
    return path


class Handler(BaseHTTPRequestHandler):
    server_version = "YTDownloader/1.0"
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):  # silence request spam
        pass

    def _key_ok(self):
        if not ACCESS_KEY:
            return True
        q = parse_qs(urlparse(self.path).query)
        if (q.get("k") or [""])[0] == ACCESS_KEY:
            return True
        cookie = self.headers.get("Cookie") or ""
        for part in cookie.split(";"):
            k, _, v = part.strip().partition("=")
            if k == "ytk" and v == ACCESS_KEY:
                return True
        return False

    def _public_file_ok(self, name):
        if not PUBLIC:
            return True
        base = os.path.basename(name or "")
        with JOBS_LOCK:
            for job in JOBS.values():
                if job.get("file") and os.path.basename(job["file"]) == base:
                    return True
        return False

    # ---------- helpers ----------
    def _send_json(self, obj, code=200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def _send_bytes(self, data, ctype):
        body = data.encode("utf-8") if isinstance(data, str) else data
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_file(self, path, download=False):
        try:
            size = os.path.getsize(path)
            f = open(path, "rb")
        except Exception:
            self._send_json({"error": "फ़ाइल नहीं मिली"}, 404)
            return
        ctype = mimetypes.guess_type(path)[0] or "application/octet-stream"
        name = quote(os.path.basename(path))
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(size))
        self.send_header("Accept-Ranges", "none")
        disp = "attachment" if download else "inline"
        self.send_header("Content-Disposition", "%s; filename*=UTF-8''%s" % (disp, name))
        self.end_headers()
        try:
            while True:
                chunk = f.read(256 * 1024)
                if not chunk:
                    break
                self.wfile.write(chunk)
        except (BrokenPipeError, ConnectionResetError):
            pass
        finally:
            f.close()

    def _body(self):
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        if not length:
            return {}
        raw = self.rfile.read(length)
        try:
            return json.loads(raw.decode("utf-8"))
        except Exception:
            return {}

    # ---------- GET ----------
    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        query = parse_qs(parsed.query)
        if path.startswith("/api/") and not self._key_ok():
            self._send_json({"error": "लिंक में key ज़रूरी है"}, 401)
            return
        if path in ("/", "/index.html"):
            idx = os.path.join(STATIC_DIR, "index.html")
            if os.path.isfile(idx):
                self._send_file(idx)
            elif "index.html" in EMBEDDED:
                self._send_bytes(EMBEDDED["index.html"], "text/html; charset=utf-8")
            else:
                self._send_json({"error": "not found"}, 404)
            return
        if path.startswith("/static/"):
            rel = path[len("/static/"):]
            target = os.path.normpath(os.path.join(STATIC_DIR, rel))
            if target.startswith(STATIC_DIR) and os.path.isfile(target):
                self._send_file(target)
            elif rel in EMBEDDED:
                if rel.endswith(".css"):
                    ctype = "text/css; charset=utf-8"
                elif rel.endswith(".js"):
                    ctype = "application/javascript; charset=utf-8"
                else:
                    ctype = "text/html; charset=utf-8"
                self._send_bytes(EMBEDDED[rel], ctype)
            else:
                self._send_json({"error": "not found"}, 404)
            return
        if path == "/favicon.ico":
            self.send_response(204)
            self.end_headers()
            return
        if path == "/api/config":
            free = 0
            try:
                free = shutil.disk_usage(OUT_DIR).free
            except Exception:
                pass
            self._send_json(
                {
                    "out_dir": "" if PUBLIC else OUT_DIR,
                    "free": human_size(free),
                    "ytdlp": bool(YTDLP),
                    "ffmpeg": bool(FFMPEG),
                    "importly": bool(importly_key()),
                    "hosted": HOSTED,
                    "port": PORT,
                    "public": PUBLIC,
                }
            )
            return
        if path == "/api/info":
            url = (query.get("url") or [""])[0].strip()
            if not url:
                self._send_json({"error": "लिंक डालें"}, 400)
                return
            try:
                self._send_json(fetch_info(url))
            except subprocess.TimeoutExpired:
                self._send_json({"error": "जानकारी लाने में बहुत देर हुई"}, 504)
            except Exception as e:  # noqa: BLE001
                self._send_json({"error": str(e)}, 500)
            return
        if path == "/api/jobs":
            with JOBS_LOCK:
                jobs = [public_job(JOBS[j]) for j in JOBS_ORDER if j in JOBS]
            self._send_json({"jobs": jobs})
            return
        if path == "/api/files":
            if PUBLIC:
                self._send_json({"files": [], "out_dir": "", "public": True})
                return
            self._send_json({"files": list_files(), "out_dir": OUT_DIR})
            return
        if path == "/api/clipboard":
            try:
                out = subprocess.run(
                    ["termux-clipboard-get"], capture_output=True, text=True, timeout=5, env=ENV
                )
                self._send_json({"text": (out.stdout or "").strip()})
            except Exception:
                self._send_json({"error": "क्लिपबोर्ड उपलब्ध नहीं"}, 501)
            return
        if path == "/api/file":
            name = (query.get("name") or [""])[0]
            if not self._public_file_ok(name):
                self._send_json({"error": "यह फ़ाइल उपलब्ध नहीं"}, 403)
                return
            target = safe_path(name)
            if not target:
                self._send_json({"error": "फ़ाइल नहीं मिली"}, 404)
                return
            self._send_file(target, download=(query.get("dl") or ["0"])[0] == "1")
            return
        if path == "/api/debug":
            import glob
            url = (query.get("url") or [""])[0].strip() or "https://www.youtube.com/watch?v=jNQXAC9IVRw"
            out = {"importly": bool(importly_key()), "hosted": HOSTED}
            try:
                v = subprocess.run(list(YTDLP) + ["--version"], capture_output=True, text=True, timeout=20, env=ENV)
                out["ytdlp"] = (v.stdout or "").strip()
            except Exception as e:
                out["ytdlp"] = str(e)
            try:
                du = subprocess.run(["du", "-sh", "/app", OUT_DIR, "/root/.cache"], capture_output=True, text=True, timeout=20, env=ENV)
                out["disk"] = (du.stdout or "").strip()
            except Exception as e:
                out["disk"] = str(e)
            out["clients"] = {}
            for c in YT_CLIENTS.split(","):
                c = c.strip()
                if not c:
                    continue
                try:
                    pr = subprocess.run(list(YTDLP) + ["-v", "--simulate", "--no-playlist", "--extractor-args", "youtube:player_client=" + c, url], capture_output=True, text=True, timeout=45, env=ENV)
                    txt = (pr.stderr or "") + (pr.stdout or "")
                    key = [l for l in txt.splitlines() if "PO Token" in l or "ERROR" in l or "player" in l.lower() or "[debug] [youtube]" in l]
                    out["clients"][c] = {"rc": pr.returncode, "lines": key[-12:]}
                except Exception as e:
                    out["clients"][c] = {"error": str(e)}
            self._send_json(out)
            return
        if path == "/api/version":
            self._send_json({"version": "1.0", "out_dir": OUT_DIR})
            return
        self._send_json({"error": "not found"}, 404)

    # ---------- POST ----------
    def do_POST(self):
        parsed = urlparse(self.path)
        path = parsed.path
        if path.startswith("/api/") and not self._key_ok():
            self._send_json({"error": "लिंक में key ज़रूरी है"}, 401)
            return
        body = self._body()
        if path == "/api/download":
            url = (body.get("url") or "").strip()
            mode = body.get("mode") or "video"
            if mode not in ("video", "clip", "audio"):
                self._send_json({"error": "ग़लत मोड"}, 400)
                return
            if not url:
                self._send_json({"error": "लिंक डालें"}, 400)
                return
            start = parse_time(body.get("start"))
            end = parse_time(body.get("end"))
            if mode == "clip":
                if start is None or end is None:
                    self._send_json({"error": "शुरुआत और अंत का समय डालें"}, 400)
                    return
                if end <= start:
                    self._send_json({"error": "अंत का समय शुरुआत से बड़ा हो"}, 400)
                    return
                if end - start < 1:
                    self._send_json({"error": "क्लिप कम से कम 1 सेकंड की हो"}, 400)
                    return
                if end - start > 1800:
                    self._send_json({"error": "क्लिप 30 मिनट से बड़ी न हो"}, 400)
                    return
            jid = uuid.uuid4().hex[:12]
            quality = 0
            try:
                quality = int(body.get("quality") or 0)
            except (TypeError, ValueError):
                quality = 0
            job = {
                "id": jid,
                "url": url,
                "mode": mode,
                "quality": quality if mode != "audio" else 0,
                "audio_only": bool(body.get("audio_only")) and mode == "clip",
                "start": start or 0,
                "end": end or 0,
                "title": (body.get("title") or "").strip(),
                "thumbnail": (body.get("thumbnail") or "").strip(),
                "video_id": (body.get("video_id") or "").strip(),
                "status": "queued",
                "percent": 0,
                "stage": "कतार में",
                "created": time.time(),
                "cancelled": False,
            }
            if mode == "clip":
                job["clip_label"] = "%s – %s" % (fmt_ts(start), fmt_ts(end))
            with JOBS_LOCK:
                JOBS[jid] = job
                JOBS_ORDER.append(jid)
            start_job(job)
            self._send_json({"ok": True, "id": jid})
            return
        if path == "/api/cancel":
            jid = body.get("id") or ""
            with JOBS_LOCK:
                job = JOBS.get(jid)
            if not job:
                self._send_json({"error": "जॉब नहीं मिली"}, 404)
                return
            job["cancelled"] = True
            proc = job.get("proc")
            if proc:
                try:
                    proc.terminate()
                except Exception:
                    pass
            job["stage"] = "रद्द किया जा रहा है"
            self._send_json({"ok": True})
            return
        if path == "/api/delete":
            if PUBLIC:
                self._send_json({"error": "पब्लिक मोड में हटाना बंद है"}, 403)
                return
            name = body.get("name") or ""
            target = safe_path(name)
            if not target:
                self._send_json({"error": "फ़ाइल नहीं मिली"}, 404)
                return
            try:
                os.remove(target)
            except Exception as e:  # noqa: BLE001
                self._send_json({"error": str(e)}, 500)
                return
            self._send_json({"ok": True})
            return
        if path == "/api/open":
            if PUBLIC:
                self._send_json({"error": "पब्लिक मोड में बंद है"}, 403)
                return
            name = body.get("name") or ""
            target = safe_path(name)
            if not target:
                self._send_json({"error": "फ़ाइल नहीं मिली"}, 404)
                return
            try:
                subprocess.Popen(["termux-open", target], env=ENV)
                self._send_json({"ok": True})
            except Exception:
                self._send_json({"error": "termux-open नहीं मिला"}, 501)
            return
        if path == "/api/job/remove":
            if PUBLIC:
                self._send_json({"error": "पब्लिक मोड में बंद है"}, 403)
                return
            jid = body.get("id") or ""
            with JOBS_LOCK:
                JOBS.pop(jid, None)
                if jid in JOBS_ORDER:
                    JOBS_ORDER.remove(jid)
            self._send_json({"ok": True})
            return
        self._send_json({"error": "not found"}, 404)


def auto_cleanup_loop():
    while True:
        time.sleep(300)
        try:
            now = time.time()
            for name in os.listdir(OUT_DIR):
                path = os.path.join(OUT_DIR, name)
                if not os.path.isfile(path):
                    continue
                age = now - os.path.getmtime(path)
                part = name.endswith((".part", ".ytdl", ".temp"))
                if age > (1800 if part else 3600):
                    try:
                        os.remove(path)
                    except Exception:
                        pass
        except Exception:
            pass


def main():
    if not YTDLP:
        print("!! yt-dlp नहीं मिला — install.sh फिर से चलाएँ")
    if not FFMPEG:
        print("!! ffmpeg नहीं मिला — pkg install ffmpeg")
    if importly_key():
        print(
            "Importly fallback: चालू (%s)"
            % ("सीधे Importly — yt-dlp रोका गया है" if HOSTED else "yt-dlp फेल होने पर")
        )
    else:
        print("Importly fallback: बंद (IMPORTLY_API_KEY सेट नहीं)")
    if PUBLIC:
        threading.Thread(target=auto_cleanup_loop, daemon=True).start()
    print("YT Downloader चालू: http://%s:%d" % (HOST, PORT))
    print("फ़ाइलें यहाँ सेव होंगी: %s" % OUT_DIR)
    httpd = ThreadingHTTPServer((HOST, PORT), Handler)
    httpd.daemon_threads = True
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nबंद किया गया")


if __name__ == "__main__":
    main()
