/* ================= Umut AI Video — arayüz mantığı ================= */
"use strict";

const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));

/* ---------- Durum ---------- */
const state = {
  text:  { fmt:"16:9", res:"720", voice:"kadin", speed:"normal", encoder:"auto",
           music:"uretilen", volume:22, seconds:60, src:"ai", selected:new Set(), uploads:[] },
  photos:{ fmt:"16:9", res:"720", voice:"kadin", speed:"normal", encoder:"auto",
           music:"uretilen", volume:22, seconds:60, src:"ai", files:[] },
};

function toast(msg, isErr = false) {
  const t = $("#toast");
  t.textContent = msg;
  t.className = "toast" + (isErr ? " err" : "");
  t.hidden = false;
  clearTimeout(t._h);
  t._h = setTimeout(() => { t.hidden = true; }, 4200);
}

async function api(url, opts) {
  const r = await fetch(url, opts);
  if (!r.ok) {
    let msg = "İstek başarısız (" + r.status + ")";
    try { const j = await r.json(); if (j.detail) msg = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail); } catch (e) {}
    throw new Error(msg);
  }
  return r.json();
}

/* ---------- Sekmeler ---------- */
$$(".tab").forEach(btn => btn.addEventListener("click", () => {
  $$(".tab").forEach(b => b.classList.toggle("active", b === btn));
  $$(".panel").forEach(p => p.classList.toggle("active",
    p.id === "panel-" + btn.dataset.tab));
  if (btn.dataset.tab === "videos") loadVideos();
}));

/* ---------- Sistem durumu çipleri ---------- */
async function loadStatus() {
  const box = $("#statusChips");
  try {
    const s = await api("/api/status");
    const chips = [];
    if (s.gpu) chips.push({ t: "🎮 " + s.gpu, c: "ok" });
    if (s.qsv && s.qsv.available) chips.push({ t: "⚡ Intel QSV hazır", c: "ok" });
    else chips.push({ t: "💻 Yazılım kodlama", c: "" });
    const names = (s.tts || []).map(b => b.id === "piper" ? "Piper" : b.id === "edge" ? "Edge TTS" : "Yerel ses");
    if (names.length) chips.push({ t: "🎙 " + names.join(" · "), c: "ok" });
    else chips.push({ t: "🎙 Seslendirme kurulu değil", c: "warn" });
    if (s.ollama && s.ollama.available) chips.push({ t: "🧠 Yerel LLM: " + (s.ollama.models[0] || ""), c: "ok" });
    chips.push({ t: "⏳ 10 dk'ya kadar", c: "" });
    box.innerHTML = chips.map(c => `<span class="chip ${c.c}">${escapeHtml(c.t)}</span>`).join("");
  } catch (e) {
    box.innerHTML = `<span class="chip warn">Sistem durumu okunamadı</span>`;
  }
}
function escapeHtml(s){return String(s).replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));}

/* ---------- Ayar alanı şablonu ---------- */
function settingsHTML(withSpeed) {
  return `
  <label class="field"><span>En-boy oranı</span>
    <div class="seg" data-key="fmt">
      <button type="button" data-v="16:9" class="on">16:9 yatay</button>
      <button type="button" data-v="9:16">9:16 dikey</button>
      <button type="button" data-v="1:1">1:1 kare</button>
    </div></label>
  <label class="field"><span>Çözünürlük</span>
    <div class="seg" data-key="res">
      <button type="button" data-v="720" class="on">720p HD</button>
      <button type="button" data-v="1080">1080p Full HD</button>
    </div></label>
  <label class="field"><span>Seslendirme sesi</span>
    <select data-key="voice">
      <option value="kadin">Kadın ses</option>
      <option value="erkek">Erkek ses</option>
    </select></label>
  ${withSpeed ? `
  <label class="field"><span>Seslendirme hızı</span>
    <select data-key="speed">
      <option value="yavas">Yavaş</option>
      <option value="normal" selected>Normal</option>
      <option value="hizli">Hızlı</option>
    </select></label>` : ""}
  <label class="field"><span>Kodlayıcı</span>
    <select data-key="encoder">
      <option value="auto">Otomatik (önerilen)</option>
      <option value="qsv">Intel GPU hızlandırma (QSV)</option>
      <option value="x264">Yazılım (libx264)</option>
    </select></label>
  <label class="field"><span>Arka plan müziği</span>
    <select data-key="music">
      <option value="uretilen">Üretilen müzik (yerel, telifsiz)</option>
      <option value="dosya">Kendi müzik dosyam</option>
      <option value="yok">Müzik yok</option>
    </select>
    <input type="file" accept="audio/*" class="file-inline" data-key="music_file"></label>
  <label class="field"><span>Müzik sesi: <b class="vol-label">%22</b></span>
    <input type="range" min="0" max="60" value="22" data-key="volume"></label>`;
}

/* Görsel kaynağı seçicisi: Yapay zekâ / İnternet / İkisi */
function updateSearchButton() {
  const btn = $("#t-search");
  if (!btn) return;
  const m = { ai: "🎨 Yapay Zekâ Görseli Üret (⏱ ~4 dk)",
              internet: "🔍 İnternette Görsel Ara",
              hepsi: "🔍 İkisini Birden Ara" };
  btn.textContent = m[state.text.src] || m.internet;
}

function bindSrc(sel, key) {
  const seg = $(sel);
  if (!seg) return;
  seg.addEventListener("click", e => {
    const b = e.target.closest("button");
    if (!b) return;
    $$("button", seg).forEach(x => x.classList.toggle("on", x === b));
    state[key].src = b.dataset.v;
    if (key === "text") {
      state.text.selected.clear();          // yeni kaynakla taze sonuç
      $$("#t-grid .img-cell").forEach(c => c.classList.remove("sel"));
      updateImgCountLocal();
      updateSearchButton();
      const topic = $("#t-topic").value.trim();
      if (topic.length >= 3 && !state.text.uploads.length) {
        if (state.text.src === "ai") {
          // AI ücretsiz limiti nedeniyle (45 sn/görsel) otomatik değil, bilinçli tetik
          toast("Yapay zekâ görselleri hazır: “Üret” düğmesine basın (~4 dk)");
        } else {
          _autoQuery = "";
          searchImages({ auto: true });
        }
      }
    }
  });
}

function bindSettings(container, key, withSpeed) {  const grid = $(".settings-grid", container);
  grid.innerHTML = settingsHTML(withSpeed);

  $$(".seg", grid).forEach(seg => {
    seg.addEventListener("click", e => {
      const b = e.target.closest("button"); if (!b) return;
      $$("button", seg).forEach(x => x.classList.toggle("on", x === b));
      state[key][seg.dataset.key] = b.dataset.v;
    });
  });
  $$("select[data-key]", grid).forEach(sel => {
    sel.addEventListener("change", () => { state[key][sel.dataset.key] = sel.value; });
  });
  const vol = $('input[data-key="volume"]', grid);
  vol.addEventListener("input", () => {
    state[key].volume = +vol.value;
    $(".vol-label", vol.closest("label")).textContent = "%" + vol.value;
  });
  const mus = $('select[data-key="music"]', grid);
  const mfile = $('input[data-key="music_file"]', grid);
  mus.addEventListener("change", () => {
    state[key].music = mus.value;
    mfile.classList.toggle("show", mus.value === "dosya");
  });
}

/* ---------- Metin üretimii ---------- */
async function generateNarration(prefix) {
  const topic = $("#" + prefix + "-topic").value.trim();
  const seconds = +$("#" + prefix + "-seconds").value;
  const tone = prefix === "t" ? $("#t-tone").value : "bilgilendirici";
  const keywords = prefix === "t" ? $("#t-keywords").value.trim() : "";
  if (!topic) { toast("Önce konu yazın", true); return; }

  const btn = $("#" + prefix + "-gen");
  btn.disabled = true; const old = btn.textContent;
  btn.textContent = "⏳ Üretiliyor…";
  try {
    const r = await api("/api/narration", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ topic, seconds, tone, keywords, allow_ollama: true }),
    });
    $("#" + prefix + "-text").value = r.text;
    updateWords(prefix);
    toast(r.generator === "ollama"
      ? "Anlatım yerel yapay zekâ ile üretildi ✍️"
      : "Anlatım hazır — dilediğiniz gibi düzenleyebilirsiniz ✍️");
    // Metin üretilir üretilmez konuya uygun görseller de kendiliğinden bulunsun
    // (Yapay zekâ kaynağı yavaş olduğu için yalnızca internet kaynağında otomatik)
    if (prefix === "t" && !state.text.selected.size && !state.text.uploads.length
        && state.text.src !== "ai") {
      searchImages({ auto: true });
    }
  } catch (e) { toast(e.message, true); }
  btn.disabled = false; btn.textContent = old;
}

function updateWords(prefix) {
  const v = $("#" + prefix + "-text").value.trim();
  const n = v ? v.split(/\s+/).length : 0;
  const el = $("#" + prefix + "-words");
  if (el) el.textContent = n + " kelime";
}

/* ---------- Görsel arama (metin paneli) ---------- */
let _autoTimer = null;
let _autoQuery = "";

/* Konu yazıldığında görselleri kendiliğinden bul: kullanıcı arama
   düğmesine basmak zorunda değil. */
function scheduleAutoSearch() {
  clearTimeout(_autoTimer);
  _autoTimer = setTimeout(async () => {
    const topic = $("#t-topic").value.trim();
    if (topic.length < 3) return;
    if (state.text.src === "ai") return;           // AI yavaş (45 sn/görsel): elle tetiklenir
    if (state.text.uploads.length) return;      // kendi fotoğrafı yüklenmişse gerek yok
    if (state.text.selected.size) return;       // seçim zaten yapılmış
    if (_autoQuery === topic) return;           // aynı konu için tekrar arama
    await searchImages({ auto: true });
  }, 1300);
}

async function searchImages(opts) {
  const auto = !!(opts && opts.auto);
  const isAI = state.text.src === "ai";
  const topic = $("#t-topic").value.trim();
  const kw = $("#t-keywords").value.trim();
  const query = topic || kw;
  if (!query) { if (!auto) toast("Önce konu yazın", true); return; }

  const btn = $("#t-search");
  const old = btn.textContent;
  if (isAI) toast("🎨 Görseller yapay zekâ ile üretiliyor — ücretsiz limit nedeniyle ~45 sn aralıkla (en fazla ~4 dk)");
  if (!auto) { btn.disabled = true; btn.textContent = isAI ? "🎨 Üretiliyor… (~4 dk)" : "⏳ Aranıyor…"; }
  else { btn.textContent = isAI ? "🎨 Üretiliyor… (~4 dk)" : "⏳ Otomatik aranıyor…"; }
  try {
    const r = await api("/api/images/search", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ query, limit: isAI ? 6 : 16, source: state.text.src, fmt: state.text.fmt }),
    });
    _autoQuery = query;
    renderGrid(r.items);
    if (!r.items.length) {
      if (!auto) toast("Görsel bulunamadı — fotoğraf yükleyebilirsiniz", true);
    } else if (auto) {
      // Sonuçların tamamını seç: video doğrudan bu görsellerle üretilsin
      state.text.selected.clear();
      r.items.forEach(it => state.text.selected.add(it.id));
      $$("#t-grid .img-cell").forEach(c => c.classList.add("sel"));
      updateImgCountLocal();
      const badge = $("#t-img-count");
      badge.textContent = r.items.length + (isAI ? " görsel yapay zekâ ile üretildi ✓" : " görsel otomatik bulundu ✓");
      badge.title = isAI
        ? "Konunuza özel yapay zekâ görselleri; seçimi değiştirebilirsiniz"
        : "Konunuza göre internette bulundu; istediğiniz görseli seçimden çıkarabilirsiniz";
    } else {
      toast(r.count + " görsel hazır (" + r.took + " sn)");
    }
  } catch (e) { if (!auto) toast(e.message, true); }
  btn.disabled = false; btn.textContent = old;
}

function renderGrid(items) {
  const grid = $("#t-grid");
  if (!items.length) {
    grid.innerHTML = `<div class="empty">Sonuç yok — farklı bir konu deneyin veya fotoğraf yükleyin.</div>`;
    return;
  }
  grid.innerHTML = items.map(it => `
    <button class="img-cell${state.text.selected.has(it.id) ? " sel" : ""}" data-id="${it.id}" title="${escapeHtml(it.title)}">
      <img src="${it.preview}" loading="lazy" alt="${escapeHtml(it.title)}">
      <span class="tick">✓</span>
      <span class="src">${escapeHtml(it.source)}</span>
    </button>`).join("");
  $$(".img-cell", grid).forEach(cell => cell.addEventListener("click", () => {
    const id = cell.dataset.id;
    if (state.text.selected.has(id)) state.text.selected.delete(id);
    else state.text.selected.add(id);
    cell.classList.toggle("sel", state.text.selected.has(id));
    updateImgCount();
  }));
  updateImgCount();
}
function updateImgCount() {
  $("#t-img-count").textContent = state.text.selected.size + " seçili";
}

/* ---------- Metin paneline fotoğraf yükleme ---------- */
function addTextFiles(fileList) {
  const files = Array.from(fileList).filter(f => f.type.startsWith("image/"));
  if (!files.length) return;
  state.text.uploads.push(...files);
  const grid = $("#t-grid");
  if ($(".empty", grid)) grid.innerHTML = "";
  files.forEach((f, i) => {
    const id = "local_" + (state.text.uploads.length - files.length + i);
    const url = URL.createObjectURL(f);
    const el = document.createElement("div");
    el.className = "img-cell sel";
    el.dataset.local = "1";
    el.innerHTML = `<img src="${url}" alt=""><span class="tick">✓</span><span class="src">📁 ${escapeHtml(f.name.slice(0, 22))}</span>`;
    grid.appendChild(el);
  });
  updateImgCountLocal();
  toast(files.length + " fotoğraf yüklendi — bu fotoğraflar videoda kullanılacak");
}
function updateImgCountLocal() {
  const n = state.text.uploads.length;
  $("#t-img-count").textContent = n
    ? n + " yüklendi (öncelikli)"
    : state.text.selected.size + " seçili";
}

/* ---------- Fotoğraf paneli ---------- */
function addPhotos(fileList) {
  const files = Array.from(fileList).filter(f => f.type.startsWith("image/"));
  if (!files.length) return;
  state.photos.files.push(...files);
  renderPhotos();
}
function renderPhotos() {
  const strip = $("#p-strip");
  $("#p-img-count").textContent = state.photos.files.length + " fotoğraf";
  if (!state.photos.files.length) {
    strip.innerHTML = "";
    return;
  }
  strip.innerHTML = state.photos.files.map((f, i) => `
    <div class="photo-card" data-i="${i}">
      <span class="no">${i + 1}</span>
      <img src="${URL.createObjectURL(f)}" alt="">
      <div class="ops">
        <button data-op="up" title="Yukarı">↑</button>
        <button data-op="down" title="Aşağı">↓</button>
        <button data-op="del" title="Sil">✕</button>
      </div>
    </div>`).join("");
  $$(".photo-card .ops button", strip).forEach(b => b.addEventListener("click", () => {
    const i = +b.closest(".photo-card").dataset.i;
    const op = b.dataset.op;
    const arr = state.photos.files;
    if (op === "del") arr.splice(i, 1);
    else if (op === "up" && i > 0) { [arr[i - 1], arr[i]] = [arr[i], arr[i - 1]]; }
    else if (op === "down" && i < arr.length - 1) { [arr[i + 1], arr[i]] = [arr[i], arr[i + 1]]; }
    renderPhotos();
  }));
}

/* ---------- Video oluşturma ---------- */
function collectSettings(key) {
  const s = state[key];
  return { fmt: s.fmt, res: s.res, voice: s.voice, speed: s.speed,
           encoder: s.encoder, music: s.music, volume: s.volume };
}

async function createJob(prefix) {
  const key = prefix === "t" ? "text" : "photos";
  const s = state[key];
  const btn = $("#" + prefix + "-create");
  const text = $("#" + prefix + "-text").value.trim();
  const topic = $("#" + prefix + "-topic").value.trim();
  const seconds = +$("#" + prefix + "-seconds").value;

  const fd = new FormData();
  fd.append("mode", key === "text" ? "text" : "photos");
  fd.append("topic", topic);
  fd.append("text", text);
  fd.append("fmt", s.fmt);
  fd.append("res", s.res);
  fd.append("image_source", s.src || "ai");
  fd.append("seconds", String(seconds));
  fd.append("tone", prefix === "t" ? $("#t-tone").value : "bilgilendirici");
  fd.append("keywords", prefix === "t" ? $("#t-keywords").value.trim() : "");
  fd.append("tts", "auto");
  fd.append("voice", s.voice);
  fd.append("speed", s.speed);
  fd.append("encoder", s.encoder);
  fd.append("music_mode", s.music);
  fd.append("music_volume", (s.volume / 100).toFixed(2));

  if (key === "text") {
    if (!text && !topic) { toast("Konu veya anlatım metni gerekli", true); return; }
    fd.append("image_selection", JSON.stringify(Array.from(s.selected)));
    s.uploads.forEach(f => fd.append("photos", f));
    if (s.music === "dosya") {
      const mf = $('input[data-key="music_file"]', $('[data-settings="text"]')).files[0];
      if (mf) fd.append("music_file", mf); else { toast("Müzik dosyası seçin", true); return; }
    }
  } else {
    // Fotoğraf yoksa da olur: uygulama konuya göre internette görsel arar
    if (!s.files.length && !topic && !text) {
      toast("Fotoğraf yükleyin ya da konu/metin yazın — görselleri uygulama kendisi bulur", true);
      return;
    }
    s.files.forEach(f => fd.append("photos", f));
    fd.append("image_selection", "[]");
    if (s.music === "dosya") {
      const mf = $('input[data-key="music_file"]', $('[data-settings="photos"]')).files[0];
      if (mf) fd.append("music_file", mf); else { toast("Müzik dosyası seçin", true); return; }
    }
  }

  btn.disabled = true;
  const old = btn.textContent;
  btn.textContent = "⏳ Başlatılıyor…";
  try {
    const r = await api("/api/jobs", { method: "POST", body: fd });
    _jobIds[prefix] = r.job_id;
    $("#" + prefix + "-progress").hidden = false;
    $("#" + prefix + "-result").hidden = true;
    $("#" + prefix + "-logs").classList.remove("show");
    $("#" + prefix + "-progress").scrollIntoView({ behavior: "smooth", block: "center" });
    pollJob(prefix, r.job_id);
  } catch (e) {
    toast(e.message, true);
    btn.disabled = false; btn.textContent = old;
  }
}

async function pollJob(prefix, id) {
  const fill = $("#" + prefix + "-pfill");
  const step = $("#" + prefix + "-pstep");
  const pct = $("#" + prefix + "-ppct");
  const logsEl = $("#" + prefix + "-logs");
  const btn = $("#" + prefix + "-create");

  const timer = setInterval(async () => {
    let j;
    try { j = await api("/api/jobs/" + id); }
    catch (e) {
      clearInterval(timer); btn.disabled = false;
      const m = e.message || "";
      toast(/404|bulunamad/i.test(m)
        ? "⚠️ Sunucu yeniden başladı — video kayboldu. Lütfen tekrar oluşturun."
        : m, true);
      return;
    }

    fill.style.width = (j.progress || 0) + "%";
    step.textContent = j.step || "";
    pct.textContent = (j.progress || 0) + "%";
    if (j.logs && j.logs.length) {
      logsEl.textContent = j.logs.join("\n");
      logsEl.classList.add("show");
      logsEl.scrollTop = logsEl.scrollHeight;
    }

    if (j.status === "basarili") {
      clearInterval(timer);
      btn.disabled = false; btn.textContent = "🎬 Videoyu Oluştur";
      showResult(prefix, j.result);
      toast("Video hazır! 🎉");
      loadVideos();
    } else if (j.status === "hata") {
      clearInterval(timer);
      btn.disabled = false; btn.textContent = "🎬 Videoyu Oluştur";
      step.textContent = "Hata: " + (j.error || "Bilinmeyen hata");
      toast(j.error || "Video oluşturulamadı", true);
    }
  }, 1200);
}

function showResult(prefix, res) {
  const box = $("#" + prefix + "-result");
  box.hidden = false;
  const mb = (res.size / 1048576).toFixed(1);
  const mins = Math.floor(res.duration / 60), secs = Math.round(res.duration % 60);
  const enc = res.encoder === "qsv" ? "Intel QSV (GPU)" : "libx264 (CPU)";
  box.innerHTML = `
    <video controls src="/api/jobs/${currentJobId(prefix)}/download"></video>
    <div class="row">
      <a class="btn primary" href="/api/jobs/${currentJobId(prefix)}/download" download="${escapeHtml(res.name)}">⬇️ MP4 İndir</a>
      <span class="meta">${mins}:${String(secs).padStart(2, "0")} · ${res.resolution} · ${mb} MB · ${enc} · ${res.slides} slayt</span>
    </div>`;
}
let _jobIds = {};
function currentJobId(prefix){ return _jobIds[prefix] || ""; }

/* ---------- Videolarım ---------- */
async function loadVideos() {
  const grid = $("#v-grid");
  try {
    const r = await api("/api/outputs");
    if (!r.items.length) {
      grid.innerHTML = `<div class="empty">Henüz video yok — ilk videonuzu oluşturun.</div>`;
      return;
    }
    grid.innerHTML = r.items.map(it => {
      const d = new Date(it.mtime * 1000);
      const mb = (it.size / 1048576).toFixed(1);
      return `
      <div class="video-card" data-name="${escapeHtml(it.name)}">
        <video controls preload="none" src="/api/outputs/${encodeURIComponent(it.name)}"></video>
        <div class="info">
          <div class="name">${escapeHtml(it.name)}</div>
          <div class="meta">${mb} MB · ${d.toLocaleString("tr-TR")}</div>
          <div class="row">
            <a class="btn primary" href="/api/outputs/${encodeURIComponent(it.name)}" download>⬇️ İndir</a>
            <button class="btn danger" data-del="${escapeHtml(it.name)}">🗑 Sil</button>
          </div>
        </div>
      </div>`;
    }).join("");
    $$("[data-del]", grid).forEach(b => b.addEventListener("click", async () => {
      if (!confirm("Bu video silinsin mi?")) return;
      try {
        await api("/api/outputs/" + encodeURIComponent(b.dataset.del), { method: "DELETE" });
        toast("Video silindi");
        loadVideos();
      } catch (e) { toast(e.message, true); }
    }));
  } catch (e) {
    grid.innerHTML = `<div class="empty">Videolar okunamadı: ${escapeHtml(e.message)}</div>`;
  }
}

/* ---------- Kurulum ---------- */
function init() {
  bindSettings($('[data-settings="text"]'), "text", true);
  bindSettings($('[data-settings="photos"]'), "photos", false);
  bindSrc("#t-src", "text");
  bindSrc("#p-src", "photos");
  updateSearchButton();

  // hızlı seçiciler
  $("#t-gen").addEventListener("click", () => generateNarration("t"));
  $("#p-gen").addEventListener("click", () => generateNarration("p"));
  $("#t-search").addEventListener("click", () => searchImages());
  $("#t-topic").addEventListener("input", scheduleAutoSearch);
  $("#t-keywords").addEventListener("input", scheduleAutoSearch);
  $("#t-files").addEventListener("change", e => addTextFiles(e.target.files));
  $("#p-files").addEventListener("change", e => addPhotos(e.target.files));
  $("#t-create").addEventListener("click", () => createJob("t"));
  $("#p-create").addEventListener("click", () => createJob("p"));
  $("#v-refresh").addEventListener("click", loadVideos);

  $("#t-text").addEventListener("input", () => updateWords("t"));
  $("#t-seconds").addEventListener("input", e => {
    state.text.seconds = +e.target.value;
    const v = +e.target.value;
    $("#t-sec-label").textContent = v >= 60 ? (v / 60).toFixed(v % 60 ? 1 : 0) + " dk" : v + " sn";
  });
  $("#p-seconds").addEventListener("input", e => {
    state.photos.seconds = +e.target.value;
    const v = +e.target.value;
    $("#p-sec-label").textContent = v >= 60 ? (v / 60).toFixed(v % 60 ? 1 : 0) + " dk" : v + " sn";
  });

  $("#t-selectall").addEventListener("click", () => {
    $$("#t-grid .img-cell[data-id]").forEach(c => {
      state.text.selected.add(c.dataset.id); c.classList.add("sel");
    });
    updateImgCountLocal();
  });
  $("#t-clearsel").addEventListener("click", () => {
    state.text.selected.clear();
    $$("#t-grid .img-cell[data-id]").forEach(c => c.classList.remove("sel"));
    updateImgCountLocal();
  });

  // Fotoğraflar: sürükle-bırak
  const dz = $("#p-drop");
  dz.addEventListener("click", () => $("#p-files").click());
  ["dragenter", "dragover"].forEach(ev => dz.addEventListener(ev, e => {
    e.preventDefault(); dz.classList.add("over");
  }));
  ["dragleave", "drop"].forEach(ev => dz.addEventListener(ev, e => {
    e.preventDefault(); dz.classList.remove("over");
  }));
  dz.addEventListener("drop", e => addPhotos(e.dataTransfer.files));

  // Hız seçici (fotoğraf paneli)
  const sp = $("#p-speed2");
  sp.innerHTML = `<option value="yavas">Yavaş</option><option value="normal" selected>Normal</option><option value="hizli">Hızlı</option>`;
  sp.addEventListener("change", () => { state.photos.speed = sp.value; });

  loadStatus();
  loadVideos();
}

document.addEventListener("DOMContentLoaded", init);
