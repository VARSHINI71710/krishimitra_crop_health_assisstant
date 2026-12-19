/* KrishiMitra web app (vanilla JavaScript, no build step).
   Four screens: Scan, Weather, Plan, My farm. Talks to the FastAPI backend at /api. */
(() => {
  'use strict';

  // ------------------------------------------------------------- state ----
  const MAX_MB = 8;
  const state = {
    lang: load('km_lang', 'en'),
    location: load('km_location', null),   // {name, lat, lon}
    options: null,
    health: null,
    scanCrop: '',                          // '' = not sure
    file: null,
    stage: 'vegetative',
    last: { scan: null, weather: null, plan: null, farm: null },
    view: 'scan',
  };

  // ------------------------------------------------------------ helpers ---
  const $ = sel => document.querySelector(sel);
  const t = key => (I18N[state.lang] && I18N[state.lang][key]) || I18N.en[key] || key;
  const L = obj => (obj && typeof obj === 'object') ? (obj[state.lang] ?? obj.en ?? '') : (obj ?? '');
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const num = n => new Intl.NumberFormat('en-IN').format(Math.round(n));
  const pct = x => `${Math.round(x * 100)}%`;
  const locale = () => (state.lang === 'ta' ? 'ta-IN' : 'en-IN');
  const fmtDay = iso => new Date(iso + 'T00:00:00').toLocaleDateString(locale(), { weekday: 'short', day: 'numeric', month: 'short' });
  const fmtDateTime = iso => new Date(iso).toLocaleString(locale(), { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });
  const show = (el, yes = true) => el.classList.toggle('hidden', !yes);
  const list = items => `<ul>${(items || []).map(i => `<li>${esc(i)}</li>`).join('')}</ul>`;

  function load(key, fallback) {
    try { const v = localStorage.getItem(key); return v ? JSON.parse(v) : fallback; } catch { return fallback; }
  }
  function save(key, value) {
    try { localStorage.setItem(key, JSON.stringify(value)); } catch { /* private mode: ignore */ }
  }

  let toastTimer;
  function toast(message, kind = 'error') {
    const el = $('#toast');
    el.textContent = message;
    el.className = `show toast-${kind}`;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { el.className = ''; }, 5000);
  }

  /** fetch wrapper: returns JSON or throws an Error with the server's message. */
  async function api(path, options = {}) {
    let res;
    try {
      res = await fetch(path, options);
    } catch {
      throw new Error(t('networkError'));
    }
    let body = null;
    try { body = await res.json(); } catch { /* non-JSON error page */ }
    if (!res.ok) throw new Error((body && body.detail) || t('genericError'));
    return body;
  }

  async function withLoading(loaderSel, resultSel, buttonEl, fn) {
    KM.Voice.stop();
    const col = $(loaderSel).closest('.col-result');
    const placeholder = col && col.querySelector('.result-placeholder');
    if (placeholder) show(placeholder, false);
    show($(loaderSel), true);
    show($(resultSel), false);
    if (buttonEl) buttonEl.disabled = true;
    try { await fn(); } catch (err) { toast(err.message); } finally {
      show($(loaderSel), false);
      if (buttonEl) buttonEl.disabled = false;
    }
  }

  // ---------------------------------------------------------- language ----
  function applyI18n() {
    document.documentElement.lang = state.lang;
    document.querySelectorAll('[data-i18n]').forEach(el => { el.textContent = t(el.dataset.i18n); });
    $('#langToggle').textContent = state.lang === 'en' ? 'தமிழ்' : 'English';
    if (state.options) fillSelects();
    renderCropChips();
    renderStageButtons();
    renderLocationPicker();
    updatePlanPlace();
    // Re-draw any results already on screen in the new language
    if (state.last.scan) renderScan(state.last.scan);
    if (state.last.weather) renderWeather(state.last.weather);
    if (state.last.plan) renderPlan(state.last.plan);
    if (state.last.farm) renderFarm(state.last.farm);
  }

  $('#langToggle').addEventListener('click', () => {
    KM.Voice.stop();
    state.lang = state.lang === 'en' ? 'ta' : 'en';
    save('km_lang', state.lang);
    applyI18n();
  });

  // -------------------------------------------------------- navigation ----
  function showView(name) {
    if (!['scan', 'weather', 'plan', 'farm'].includes(name)) name = 'scan';
    state.view = name;
    KM.Voice.stop();
    document.querySelectorAll('.view').forEach(v => show(v, v.id === `view-${name}`));
    document.querySelectorAll('.nav-btn').forEach(b => {
      if (b.dataset.view === name) b.setAttribute('aria-current', 'page'); else b.removeAttribute('aria-current');
    });
    if (location.hash !== `#${name}`) history.replaceState(null, '', `#${name}`);
    window.scrollTo({ top: 0 });
    if (name === 'farm') loadFarm();
  }
  document.querySelectorAll('.nav-btn').forEach(b => b.addEventListener('click', () => showView(b.dataset.view)));
  window.addEventListener('hashchange', () => showView(location.hash.slice(1)));

  // ----------------------------------------------------------- options ----
  function fillSelects() {
    const o = state.options;
    const opt = (id, name, selected) => `<option value="${esc(id)}" ${selected ? 'selected' : ''}>${esc(L(name))}</option>`;

    const keep = id => ($(id) && $(id).value) || '';
    const pc = keep('#planCrop') || 'tomato', ps = keep('#planSoil') || 'red', wc = keep('#weatherCrop');
    $('#planCrop').innerHTML = o.optimizer_crops.map(c => opt(c.id, c.name, c.id === pc)).join('');
    $('#planSoil').innerHTML = o.soils.map(s => opt(s.id, s.name, s.id === ps)).join('');
    $('#weatherCrop').innerHTML = `<option value="">${esc(t('allCrops'))}</option>` +
      o.optimizer_crops.map(c => opt(c.id, c.name, c.id === wc)).join('');
  }

  function renderCropChips() {
    if (!state.options) return;
    const chips = [{ id: '', name: { en: t('anyCrop'), ta: t('anyCrop') } }, ...state.options.scan_crops];
    $('#cropChips').innerHTML = chips.map(c =>
      `<button type="button" class="chip" data-crop="${esc(c.id)}" aria-pressed="${c.id === state.scanCrop}">${esc(L(c.name))}</button>`).join('');
    $('#cropChips').querySelectorAll('.chip').forEach(b => b.addEventListener('click', () => {
      state.scanCrop = b.dataset.crop;
      renderCropChips();
    }));
  }

  function renderStageButtons() {
    if (!state.options) return;
    $('#stageButtons').innerHTML = state.options.stages.map(s =>
      `<button type="button" class="chip !rounded-2xl !min-h-[56px]" data-stage="${esc(s.id)}" aria-pressed="${s.id === state.stage}">${esc(L(s.name))}</button>`).join('');
    $('#stageButtons').querySelectorAll('.chip').forEach(b => b.addEventListener('click', () => {
      state.stage = b.dataset.stage;
      renderStageButtons();
    }));
  }

  // ============================================================== SCAN ====
  $('#cameraBtn').addEventListener('click', () => $('#cameraInput').click());
  $('#galleryBtn').addEventListener('click', () => $('#galleryInput').click());
  $('#changePhotoBtn').addEventListener('click', () => $('#galleryInput').click());
  ['#cameraInput', '#galleryInput'].forEach(sel => $(sel).addEventListener('change', e => {
    const file = e.target.files && e.target.files[0];
    e.target.value = '';                       // allow choosing the same file again
    if (!file) return;
    if (!file.type.startsWith('image/')) return toast(t('notImage'));
    if (file.size > MAX_MB * 1024 * 1024) return toast(t('tooBig'));
    state.file = file;
    const reader = new FileReader();
    reader.onload = () => { $('#preview').src = reader.result; };
    reader.readAsDataURL(file);
    show($('#previewWrap'), true);
    show($('#pickButtons'), false);
    show($('#scanResult'), false);
  }));

  $('#analyzeBtn').addEventListener('click', () => {
    if (!state.file) return toast(t('notImage'));
    withLoading('#scanLoading', '#scanResult', $('#analyzeBtn'), async () => {
      const form = new FormData();
      form.append('file', state.file);
      if (state.scanCrop) form.append('crop_hint', state.scanCrop);
      if (state.location) form.append('place', state.location.name);
      const data = await api('/api/predict', { method: 'POST', body: form });
      state.last.scan = data;
      state.last.farm = null;                  // dashboard needs a refresh
      renderScan(data);
      $('#scanResult').scrollIntoView({ behavior: 'smooth', block: 'start' });
    });
  });

  function renderScan(d) {
    const tr = d.treatment;
    const healthy = d.is_healthy;
    const statusColor = healthy ? 'bg-leaf-50 border-green-300' : 'bg-red-50 border-red-300';
    const warnings = (d.warnings || []).map(w =>
      `<div class="rounded-xl bg-amber-50 border border-amber-200 text-amber-900 px-3 py-2 mt-2">⚠️ ${esc(L(w))}</div>`).join('');
    const demo = d.demo_notice
      ? `<div class="rounded-xl bg-amber-100 border border-amber-300 text-amber-900 px-3 py-2 mb-3 font-semibold">🧪 ${esc(L(d.demo_notice))}</div>` : '';
    const top3 = d.top3.map((p, i) => `
      <div class="py-2">
        <div class="flex justify-between gap-2 ${i === 0 ? 'font-bold' : ''}">
          <span>${esc(L(p.crop))} · ${esc(L(p.disease))}</span><span>${pct(p.confidence)}</span>
        </div>
        <div class="bar mt-1"><span style="width:${(p.confidence * 100).toFixed(1)}%;${i ? 'background:#a8a29e' : ''}"></span></div>
      </div>`).join('');

    const section = (icon, key, items, extra = '') => `
      <div class="advice ${extra}"><h4>${icon} ${esc(t(key))}</h4>${list(L(items))}</div>`;

    $('#scanResult').innerHTML = `
      <div class="card border-2 ${statusColor}">
        ${demo}
        <div class="flex gap-4 items-start">
          ${d.image_url ? `<img src="${esc(d.image_url)}" alt="" class="w-24 h-24 rounded-xl object-cover bg-stone-100 shrink-0">` : ''}
          <div class="min-w-0">
            <p class="text-stone-600 font-semibold">${esc(t('result'))} · ${esc(L(d.crop))}</p>
            <p class="text-2xl font-extrabold ${healthy ? 'text-leaf-700' : 'text-red-700'} leading-tight">
              ${healthy ? '✅' : '⚠️'} ${esc(L(d.disease))}
            </p>
            <p class="mt-1">${esc(t('confidence'))}: <strong>${pct(d.confidence)}</strong>
              ${d.low_confidence ? `<span class="badge lvl-Medium ml-1">${esc(t('lowConfidence'))}</span>` : ''}</p>
          </div>
        </div>
        ${warnings}
        <details class="mt-4">
          <summary class="cursor-pointer font-semibold text-leaf-700 min-h-[44px] flex items-center">${esc(t('otherPossibilities'))}</summary>
          ${top3}
        </details>
      </div>
      ${actionBar('scan')}

      <div class="card">
        ${section('🌿', 'organic', tr.organic, 'bg-leaf-50 -mx-2 px-2 rounded-xl')}
        ${section('🧴', 'chemical', tr.chemical)}
        ${section('🛡️', 'prevention', tr.prevention)}
        ${section('🔎', 'symptoms', tr.symptoms)}
        ${section('❓', 'causes', tr.causes)}
        <div class="mt-4 rounded-xl bg-stone-100 px-3 py-2 text-sm">⚠️ <strong>${esc(t('safety'))}:</strong> ${esc(L(d.safety))}</div>
      </div>

      <button id="scanAgain" class="btn-outline w-full mb-4">📷 ${esc(t('scanAnother'))}</button>`;
    show($('#scanResult'), true);
    bindActionBar($('#scanResult'), 'scan');
    $('#scanAgain').addEventListener('click', resetScan);
  }

  function resetScan() {
    state.file = null;
    state.last.scan = null;
    show($('#previewWrap'), false);
    show($('#pickButtons'), true);
    show($('#scanResult'), false);
    KM.Voice.stop();
    const ph = document.querySelector('.result-placeholder[data-for="scan"]');
    if (ph) show(ph, true);
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }

  // =========================================================== WEATHER ====
  function setLocation(loc) {
    state.location = loc;
    save('km_location', loc);
    updatePlanPlace();
  }

  function updatePlanPlace() {
    const loc = state.location || (state.options && state.options.default_location);
    $('#planPlace').textContent = loc ? loc.name : '-';
  }

  function renderLocationPicker() {
    if (!state.options) return;
    const cur = state.location || state.options.default_location;
    const presets = state.options.locations;
    const matched = presets.find(p => Math.abs(p.lat - cur.lat) < 0.01 && Math.abs(p.lon - cur.lon) < 0.01);
    const customOpt = matched ? '' : `<option value="__custom" selected>📍 ${esc(cur.name)}</option>`;

    $('#locationPicker').innerHTML = `
      <label class="label" for="districtSelect">${esc(t('district'))}</label>
      <select id="districtSelect" class="field">
        ${customOpt}
        ${presets.map(p => `<option value="${esc(p.id)}" ${matched && matched.id === p.id ? 'selected' : ''}>${esc(state.lang === 'ta' ? p.ta : p.en)}</option>`).join('')}
      </select>
      <button type="button" id="geoBtn" class="btn-outline w-full mt-3">📍 ${esc(t('useMyLocation'))}</button>
      <label class="label mt-4" for="placeSearch">${esc(t('orSearch'))}</label>
      <div class="flex gap-2">
        <input id="placeSearch" type="search" class="field" placeholder="e.g. Pollachi" autocomplete="off" />
        <button type="button" id="placeSearchBtn" class="btn-outline !px-4">${esc(t('search'))}</button>
      </div>
      <div id="placeResults" class="mt-2 space-y-2"></div>`;

    $('#districtSelect').addEventListener('change', e => {
      const p = presets.find(x => x.id === e.target.value);
      if (p) setLocation({ name: state.lang === 'ta' ? p.ta : p.en, lat: p.lat, lon: p.lon });
    });
    $('#geoBtn').addEventListener('click', useGeolocation);
    $('#placeSearchBtn').addEventListener('click', searchPlace);
    $('#placeSearch').addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); searchPlace(); } });
  }

  function useGeolocation() {
    if (!navigator.geolocation) return toast(t('locationDenied'));
    toast(t('locating'), 'ok');
    navigator.geolocation.getCurrentPosition(
      pos => {
        setLocation({ name: t('myLocation'), lat: +pos.coords.latitude.toFixed(4), lon: +pos.coords.longitude.toFixed(4) });
        renderLocationPicker();
        toast(`📍 ${t('myLocation')} ✓`, 'ok');
      },
      () => toast(t('locationDenied')),
      { timeout: 10000, maximumAge: 600000 },
    );
  }

  async function searchPlace() {
    const q = $('#placeSearch').value.trim();
    if (q.length < 2) return;
    const box = $('#placeResults');
    box.innerHTML = '<div class="spinner mx-auto"></div>';
    try {
      const { results } = await api(`/api/geocode?q=${encodeURIComponent(q)}`);
      if (!results.length) { box.innerHTML = `<p class="text-stone-600">${esc(t('noResults'))}</p>`; return; }
      box.innerHTML = results.map((r, i) =>
        `<button type="button" class="btn-outline w-full !justify-start !text-base" data-i="${i}">📍 ${esc(r.name)}${r.admin1 ? ', ' + esc(r.admin1) : ''}</button>`).join('');
      box.querySelectorAll('button').forEach(b => b.addEventListener('click', () => {
        const r = results[+b.dataset.i];
        setLocation({ name: r.name, lat: r.lat, lon: r.lon });
        renderLocationPicker();
      }));
    } catch (err) {
      box.innerHTML = '';
      toast(err.message);
    }
  }

  $('#riskBtn').addEventListener('click', () => {
    const loc = state.location || state.options.default_location;
    withLoading('#weatherLoading', '#weatherResult', $('#riskBtn'), async () => {
      const params = new URLSearchParams({ lat: loc.lat, lon: loc.lon, place: loc.name });
      if ($('#weatherCrop').value) params.set('crop', $('#weatherCrop').value);
      const data = await api(`/api/weather/risk?${params}`);
      state.last.weather = data;
      state.last.farm = null;
      renderWeather(data);
      $('#weatherResult').scrollIntoView({ behavior: 'smooth', block: 'start' });
    });
  });

  function riskCard(titleKey, part) {
    return `
      <div class="card border-lvl-${part.level}">
        <div class="flex justify-between items-center gap-2 mb-2">
          <h3 class="sub-title !mb-0">${esc(t(titleKey))}</h3>
          <span class="badge lvl-${part.level}">${esc(t(part.level))}</span>
        </div>
        <p class="font-semibold text-stone-600">${esc(t('why'))}</p>
        <div class="advice">${list(L(part.reasons))}</div>
      </div>`;
  }

  function renderWeather(d) {
    const r = d.risk;
    const riskByDate = Object.fromEntries(r.days.map(x => [x.date, x]));
    const days = d.forecast.map(f => {
      const lvl = riskByDate[f.date] ? riskByDate[f.date].fungal_level : 'Low';
      return `
        <div class="day-card">
          <p class="font-bold text-sm">${esc(fmtDay(f.date))}</p>
          <p class="text-3xl my-1" title="${esc(L(f.condition))}">${f.condition.icon}</p>
          <p class="font-bold">${Math.round(f.tmax)}° <span class="text-stone-500 font-normal">${Math.round(f.tmin)}°</span></p>
          <p class="text-sm">💧 ${f.rain_mm} mm</p>
          <p class="text-sm">💦 ${Math.round(f.rh_mean)}%</p>
          <span class="badge lvl-${lvl} !text-xs mt-1">${esc(t(lvl))}</span>
        </div>`;
    }).join('');

    $('#weatherResult').innerHTML = `
      <div class="card border-lvl-${r.overall} text-center">
        <p class="text-stone-600 font-semibold">📍 ${esc(d.place)}</p>
        <p class="text-lg font-bold mt-1">${esc(t('overallRisk'))}</p>
        <p class="mt-2"><span class="badge lvl-${r.overall} !text-2xl !px-6 !py-2">${esc(t(r.overall))}</span></p>
      </div>
      ${actionBar('weather')}
      <div class="card">
        <h3 class="sub-title">✅ ${esc(t('whatToDo'))}</h3>
        <div class="advice">${list(L(r.advice))}</div>
      </div>
      <div class="pair-grid">
        ${riskCard('fungalRisk', r.fungal)}
        ${riskCard('blightRisk', r.blight)}
      </div>
      <div class="card">
        <h3 class="sub-title">📅 ${esc(t('next7'))}</h3>
        <div class="day-strip">${days}</div>
        <details class="mt-3 text-sm text-stone-600">
          <summary class="cursor-pointer font-semibold min-h-[44px] flex items-center">${esc(t('howCalculated'))}</summary>
          <p>${esc(L(r.rules))}</p>
        </details>
      </div>`;
    show($('#weatherResult'), true);
    bindActionBar($('#weatherResult'), 'weather');
  }

  // ============================================================== PLAN ====
  const acres = $('#planAcres');
  const clampAcres = v => Math.min(100, Math.max(0.05, Math.round(v * 100) / 100));
  $('#acresMinus').addEventListener('click', () => { acres.value = clampAcres((+acres.value || 1) - 0.25); });
  $('#acresPlus').addEventListener('click', () => { acres.value = clampAcres((+acres.value || 0) + 0.25); });
  $('#planChangeLoc').addEventListener('click', () => showView('weather'));

  $('#planForm').addEventListener('submit', e => {
    e.preventDefault();
    const size = parseFloat(acres.value);
    const err = $('#planError');
    if (!(size >= 0.05 && size <= 100)) {
      err.textContent = t('acresError');
      show(err, true);
      acres.focus();
      return;
    }
    show(err, false);
    const loc = state.location || state.options.default_location;
    withLoading('#planLoading', '#planResult', $('#planBtn'), async () => {
      const data = await api('/api/optimize', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          crop: $('#planCrop').value, acres: size, soil: $('#planSoil').value, stage: state.stage,
          lat: loc.lat, lon: loc.lon, place: loc.name,
        }),
      });
      state.last.plan = data;
      state.last.farm = null;
      renderPlan(data);
      $('#planResult').scrollIntoView({ behavior: 'smooth', block: 'start' });
    });
  });

  function renderPlan(p) {
    const w = p.water, f = p.fertilizer, s = p.savings;
    const weatherNote = p.weather_note
      ? `<div class="rounded-xl bg-amber-50 border border-amber-200 text-amber-900 px-3 py-2 mb-3">ℹ️ ${esc(L(p.weather_note))}</div>` : '';
    const waterLine = w.saved_litres >= 0
      ? `<p class="text-lg">💧 <strong>${num(w.saved_litres)}</strong> ${esc(t('litres'))} · ${esc(t('perWeekWater'))} (${w.saved_pct}%)</p>`
      : `<p class="text-amber-800">🌡️ ${esc(t('extraWater'))}</p>`;

    const days = w.days.map(d => `
      <div class="flex items-center justify-between gap-3 py-3 border-b border-stone-100 last:border-0">
        <div class="min-w-0">
          <p class="font-bold">${esc(fmtDay(d.date))} ${d.rain_mm > 0 ? `<span class="text-sky-700 font-normal">· 🌧️ ${d.rain_mm} mm</span>` : ''}</p>
          <p class="text-sm text-stone-600">${esc(L(d.note))}</p>
        </div>
        ${d.irrigate
          ? `<div class="text-right shrink-0"><span class="badge bg-sky-100 text-sky-800">💧 ${esc(t('irrigate'))}</span>
               <p class="text-sm mt-1 font-semibold">${num(d.litres)} L · ${d.pump_hours} h</p></div>`
          : `<span class="badge bg-stone-100 text-stone-600 shrink-0">${esc(t('noWater'))}</span>`}
      </div>`).join('');

    const apps = f.applications.map(a => `
      <div class="rounded-2xl border-2 ${a.now ? 'border-leaf-600 bg-leaf-50' : 'border-stone-200'} p-4 mb-3">
        <div class="flex justify-between items-center gap-2 mb-1">
          <p class="font-bold">${esc(L(a.stage_name))}</p>
          <span class="badge ${a.now ? 'lvl-Low' : 'bg-stone-100 text-stone-600'}">${esc(t(a.now ? 'applyNow' : 'later'))}</span>
        </div>
        <p class="text-sm text-stone-600 mb-2">🗓️ ${esc(L(a.when))}</p>
        ${a.products.map(pr => `
          <div class="flex justify-between items-start gap-3 py-2 border-b border-stone-100 last:border-0">
            <span class="min-w-0">${esc(L(pr.name))}</span>
            <span class="shrink-0 text-right"><strong class="text-lg">${pr.kg} kg</strong><br>
              <span class="text-sm text-stone-500">${pr.bags} ${esc(t('bags'))}</span></span></div>`).join('')}
        <p class="text-sm text-stone-600 mt-1">${esc(t('cost'))}: ₹${num(a.cost_rupees)}</p>
      </div>`).join('');

    $('#planResult').innerHTML = `
      <div class="card bg-leaf-50 border-green-200">
        ${weatherNote}
        <p class="font-semibold text-stone-600">${esc(L(p.inputs.crop_name))} · ${p.inputs.acres} ac · ${esc(L(p.inputs.soil_name))}</p>
        <p class="text-lg font-bold mt-2">${esc(t('estSavings'))}</p>
        <p class="text-4xl font-extrabold text-leaf-700 my-1">₹${num(s.total_rupees)}</p>
        ${waterLine}
        <p class="text-lg">🌾 ₹${num(s.fertilizer_rupees_season)} · ${esc(t('fertSeason'))}</p>
      </div>
      ${actionBar('plan')}

      <div class="card">
        <h3 class="sub-title">💧 ${esc(t('waterSchedule'))}</h3>
        ${days}
        <div class="mt-3 grid grid-cols-2 gap-3 text-center">
          <div class="rounded-xl bg-sky-50 p-3"><p class="text-sm">${esc(t('totalWater'))}</p><p class="font-extrabold text-lg">${num(w.total_litres)} L</p></div>
          <div class="rounded-xl bg-stone-100 p-3"><p class="text-sm">${esc(t('usualHabit'))}</p><p class="font-extrabold text-lg">${num(w.baseline_litres)} L</p></div>
        </div>
        <p class="text-sm text-stone-500 mt-2">${esc(L(w.baseline_description))}</p>
      </div>

      <div class="card">
        <h3 class="sub-title">🌾 ${esc(t('fertPlan'))}</h3>
        ${apps}
        <div class="advice"><h4>📝 ${esc(t('notes'))}</h4>${list(L(f.notes))}</div>
      </div>

      <div class="card">
        <h3 class="sub-title">🟤 ${esc(t('soilTip'))}</h3>
        <p>${esc(L(p.soil_note))}</p>
        <details class="mt-3 text-sm text-stone-600">
          <summary class="cursor-pointer font-semibold min-h-[44px] flex items-center">${esc(t('assumptions'))}</summary>
          <p>${esc(L(s.assumptions))}</p>
        </details>
      </div>`;
    show($('#planResult'), true);
    bindActionBar($('#planResult'), 'plan');
  }

  // ============================================================== FARM ====
  $('#refreshFarm').addEventListener('click', () => { state.last.farm = null; loadFarm(); });

  async function loadFarm() {
    if (state.last.farm) return renderFarm(state.last.farm);
    try {
      const data = await api('/api/dashboard');
      state.last.farm = data;
      renderFarm(data);
    } catch (err) {
      $('#farmContent').innerHTML = `<div class="card text-red-700">${esc(err.message)}</div>`;
    }
  }

  function renderFarm(d) {
    const st = d.stats;
    const common = st.most_common_disease_name || null;
    const tile = (label, value, color = 'text-leaf-700') => `
      <div class="card !mb-0 text-center"><p class="text-sm text-stone-600">${esc(label)}</p>
      <p class="text-2xl font-extrabold ${color}">${value}</p></div>`;

    const alertsHtml = d.alerts.length ? d.alerts.map(a => `
      <div class="rounded-2xl border border-stone-200 border-lvl-${a.level} p-3 mb-2 bg-white">
        <div class="flex justify-between gap-2 items-start">
          <p class="font-bold">${a.kind === 'weather' ? '🌦️' : '🍃'} ${esc(state.lang === 'ta' ? a.title_ta : a.title_en)}</p>
          <span class="badge lvl-${a.level} shrink-0">${esc(t(a.level))}</span>
        </div>
        <p class="text-sm text-stone-600 mt-1">${esc(state.lang === 'ta' ? a.message_ta : a.message_en)}</p>
        <div class="flex justify-between items-center mt-2">
          <span class="text-xs text-stone-500">${esc(fmtDateTime(a.created_at))}</span>
          <button class="btn-danger !min-h-[40px] !px-3" data-dismiss="${a.id}">✖ ${esc(t('dismiss'))}</button>
        </div>
      </div>`).join('') : `<p class="text-stone-600">${esc(t('noAlerts'))}</p>`;

    const scansHtml = d.recent_scans.length ? d.recent_scans.map(s => `
      <div class="flex items-center gap-3 py-3 border-b border-stone-100 last:border-0">
        ${s.image_url ? `<img src="${esc(s.image_url)}" alt="" class="w-14 h-14 rounded-xl object-cover bg-stone-100 shrink-0" loading="lazy">`
                      : '<div class="w-14 h-14 rounded-xl bg-stone-100 shrink-0 flex items-center justify-center text-2xl">🍃</div>'}
        <div class="min-w-0 flex-1">
          <p class="font-bold ${s.is_healthy ? 'text-leaf-700' : 'text-red-700'} truncate">${s.is_healthy ? '✅' : '⚠️'} ${esc(L(s.disease_name))}</p>
          <p class="text-sm text-stone-600 truncate">${esc(L(s.crop_name))} · ${pct(s.confidence)} · ${esc(fmtDateTime(s.created_at))}${s.demo_mode ? ' · DEMO' : ''}</p>
        </div>
        <button class="btn-danger !min-h-[40px] !px-3 shrink-0" data-delete="${s.id}" aria-label="${esc(t('delete'))}">🗑️</button>
      </div>`).join('') : `<p class="text-stone-600">${esc(t('noScans'))}</p>`;

    const plansHtml = d.recent_plans.map(p => `
      <div class="flex justify-between py-2 border-b border-stone-100 last:border-0 gap-2">
        <span>${esc(L(p.summary.crop_name))} · ${p.acres} ac · ${esc(fmtDateTime(p.created_at))}</span>
        <strong class="text-leaf-700">₹${num(p.summary.total_rupees)}</strong>
      </div>`).join('');

    $('#farmContent').innerHTML = `
      <div class="grid grid-cols-2 sm:grid-cols-3 gap-3 mb-4">
        ${tile(t('totalScans'), num(st.total_scans))}
        ${tile(t('healthyPct'), st.health_pct === null ? '-' : `${st.health_pct}%`, st.health_pct !== null && st.health_pct < 50 ? 'text-red-700' : 'text-leaf-700')}
        <div class="col-span-2 sm:col-span-1">${tile(t('commonDisease'), common ? esc(L(common)) : '-', 'text-stone-800 !text-lg')}</div>
      </div>

      <div class="farm-grid">
      <div class="card"><h3 class="sub-title">🔔 ${esc(t('activeAlerts'))} (${d.alerts.length})</h3>${alertsHtml}</div>

      <div class="card"><h3 class="sub-title">📈 ${esc(t('healthTrend'))}</h3>
        <div id="trendChart" class="chart">${d.trend.length ? '' : `<p class="text-stone-600">${esc(t('noScans'))}</p>`}</div>
      </div>

      <div class="card"><h3 class="sub-title">🗂️ ${esc(t('scanHistory'))}</h3>${scansHtml}</div>

      ${d.recent_plans.length ? `<div class="card"><h3 class="sub-title">💧 ${esc(t('recentPlans'))}</h3>${plansHtml}</div>` : ''}
      </div>

      <p class="text-sm text-stone-500 text-center my-4">🤖 ${esc(t('model'))}: ${esc(t(d.model.demo_mode ? 'modelDemo' : 'modelReal'))}</p>`;

    if (d.trend.length) {
      drawHealthChart($('#trendChart'), d.trend, { healthy: t('healthyPct'), diseased: t('diseased'), title: t('healthTrend') });
    }
    $('#farmContent').querySelectorAll('[data-dismiss]').forEach(b => b.addEventListener('click', async () => {
      b.disabled = true;
      try { await api(`/api/alerts/${b.dataset.dismiss}/dismiss`, { method: 'POST' }); state.last.farm = null; loadFarm(); }
      catch (err) { toast(err.message); b.disabled = false; }
    }));
    $('#farmContent').querySelectorAll('[data-delete]').forEach(b => b.addEventListener('click', async () => {
      if (!confirm(t('confirmDelete'))) return;
      b.disabled = true;
      try { await api(`/api/scans/${b.dataset.delete}`, { method: 'DELETE' }); toast(t('deleted'), 'ok'); state.last.farm = null; loadFarm(); }
      catch (err) { toast(err.message); b.disabled = false; }
    }));
  }


  // ============================================ LISTEN / SHARE / PRINT ====
  const tt = (key, lang) => (I18N[lang] && I18N[lang][key]) || I18N.en[key] || key;
  const LL = (obj, lang) => (obj && typeof obj === 'object') ? (obj[lang] ?? obj.en ?? '') : (obj ?? '');
  const sentence = s => { s = String(s || '').trim(); return s && !/[.!?।]$/.test(s) ? s + '.' : s; };
  const fmtDayIn = (iso, lang) => new Date(iso + 'T00:00:00').toLocaleDateString(lang === 'ta' ? 'ta-IN' : 'en-IN',
    { weekday: 'short', day: 'numeric', month: 'short' });

  function actionBar(kind) {
    return `<div class="action-bar" data-kind="${kind}">
      <button type="button" class="btn-outline" data-act="listen"><span class="act-ico">🔊</span> <span>${esc(t('listen'))}</span></button>
      <button type="button" class="btn-outline" data-act="share"><span class="act-ico">📤</span> <span>${esc(t('share'))}</span></button>
      <button type="button" class="btn-outline" data-act="print" title="${esc(t('printHint'))}"><span class="act-ico">🖨️</span> <span>${esc(t('printPdf'))}</span></button>
    </div>`;
  }

  function setListening(btn, on) {
    btn.classList.toggle('speaking', on);
    btn.innerHTML = on ? `<span class="act-ico">⏹️</span> <span>${esc(t('stop'))}</span>`
                       : `<span class="act-ico">🔊</span> <span>${esc(t('listen'))}</span>`;
  }

  function bindActionBar(container, kind) {
    const bar = container.querySelector('.action-bar');
    if (!bar) return;
    const listenBtn = bar.querySelector('[data-act="listen"]');
    listenBtn.addEventListener('click', async () => {
      const V = KM.Voice;
      if (V.speaking) { V.stop(); return; }
      if (!V.supported) { toast(t('noVoice')); return; }
      await V.ready();
      let lang = state.lang;
      if (lang === 'ta' && !V.hasLanguage('ta')) { toast(t('noTamilVoice'), 'ok'); lang = 'en'; }
      setListening(listenBtn, true);
      V.speak(buildText(kind, lang, 'speech'), lang, () => setListening(listenBtn, false));
    });
    bar.querySelector('[data-act="share"]').addEventListener('click', async () => {
      const text = `${buildText(kind, state.lang, 'share')}\n\n${t('sentFrom')} ${location.origin}`;
      const how = await KM.Share.send(`KrishiMitra · ${t(REPORT_TITLE[kind])}`, text);
      if (how === 'whatsapp') toast(t('openingWhatsApp'), 'ok');
    });
    bar.querySelector('[data-act="print"]').addEventListener('click', () => {
      KM.Voice.stop();
      KM.Report.print(buildReport(kind));
    });
  }

  const REPORT_TITLE = { scan: 'reportScan', weather: 'reportWeather', plan: 'reportPlan' };

  /** Plain text of a result, for reading aloud ('speech') or sending ('share'). */
  function buildText(kind, lang, purpose) {
    const full = purpose === 'share';
    const take = (arr, n) => (arr || []).slice(0, full ? arr.length : n);
    const out = [];
    if (kind === 'scan' && state.last.scan) {
      const d = state.last.scan, tr = d.treatment;
      out.push(sentence(`${tt('result', lang)}: ${LL(d.crop, lang)}, ${LL(d.disease, lang)}`));
      out.push(sentence(`${tt('confidence', lang)} ${Math.round(d.confidence * 100)}%`));
      if (d.demo_notice) out.push(sentence(LL(d.demo_notice, lang)));
      const block = (key, items, n) => {
        const list2 = take(LL(items, lang), n);
        if (!list2.length) return;
        out.push(full ? `\n${tt(key, lang)}:\n${list2.map(x => '• ' + x).join('\n')}`
                      : `${tt(key, lang)}: ${list2.map(sentence).join(' ')}`);
      };
      block('organic', tr.organic, 2);
      if (!d.is_healthy) block('chemical', tr.chemical, 1);
      block('prevention', tr.prevention, 2);
      if (full) out.push(`\n⚠️ ${LL(d.safety, lang)}`);
    } else if (kind === 'weather' && state.last.weather) {
      const d = state.last.weather, r = d.risk;
      out.push(sentence(`${d.place}: ${tt('overallRisk', lang)} ${tt(r.overall, lang)}`));
      out.push(sentence(`${tt('fungalRisk', lang)} ${tt(r.fungal.level, lang)}`));
      out.push(sentence(`${tt('blightRisk', lang)} ${tt(r.blight.level, lang)}`));
      if (full) out.push(`\n${tt('why', lang)}\n${LL(r.fungal.reasons, lang).map(x => '• ' + x).join('\n')}`);
      const adv = take(LL(r.advice, lang), 3);
      out.push(full ? `\n${tt('whatToDo', lang)}:\n${adv.map(x => '• ' + x).join('\n')}`
                    : `${tt('whatToDo', lang)}: ${adv.map(sentence).join(' ')}`);
      if (full) {
        out.push(`\n${tt('next7', lang)}:`);
        d.forecast.forEach(f => out.push(`${fmtDayIn(f.date, lang)}: ${Math.round(f.tmax)}°/${Math.round(f.tmin)}°, ${tt('rain', lang)} ${f.rain_mm} mm, ${tt('humidity', lang)} ${Math.round(f.rh_mean)}%`));
      }
    } else if (kind === 'plan' && state.last.plan) {
      const p = state.last.plan, w = p.water, f = p.fertilizer;
      out.push(sentence(`${LL(p.inputs.crop_name, lang)}, ${p.inputs.acres} ${tt('acresWord', lang)}, ${LL(p.inputs.soil_name, lang)}`));
      out.push(sentence(`${tt('estSavings', lang)} ₹${num(p.savings.total_rupees)}`));
      const irr = w.days.filter(d => d.irrigate);
      if (irr.length) {
        out.push(full ? `\n${tt('waterSchedule', lang)}:` : sentence(`${tt('irrigate', lang)}:`));
        irr.forEach(d => out.push(sentence(`${fmtDayIn(d.date, lang)}: ${num(d.litres)} ${tt('litres', lang)}, ${d.pump_hours} ${tt('pumpHours', lang)}`)));
      } else {
        out.push(sentence(tt('noIrrigationWeek', lang)));
      }
      const now = f.applications.find(a => a.now);
      if (now) {
        out.push(full ? `\n${tt('fertPlan', lang)} (${tt('applyNow', lang)}):` : sentence(`${tt('fertPlan', lang)}, ${tt('applyNow', lang)}`));
        now.products.forEach(pr => out.push(sentence(`${LL(pr.name, lang)}: ${pr.kg} kg (${pr.bags} ${tt('bags', lang)})`)));
        out.push(sentence(LL(now.when, lang)));
      }
    }
    return out.filter(Boolean).join(full ? '\n' : ' ');
  }

  /** Printable report (opens the print dialog: print or "Save as PDF"). */
  function buildReport(kind) {
    const lang = state.lang;
    const now = new Date().toLocaleString(locale(), { day: 'numeric', month: 'long', year: 'numeric', hour: '2-digit', minute: '2-digit' });
    const ul = items => `<ul>${(items || []).map(i => `<li>${esc(i)}</li>`).join('')}</ul>`;
    let body = '', place = state.location ? state.location.name : '';

    if (kind === 'scan' && state.last.scan) {
      const d = state.last.scan, tr = d.treatment;
      const top = d.top3.map(x => `<tr><td>${esc(L(x.crop))} · ${esc(L(x.disease))}</td><td>${pct(x.confidence)}</td></tr>`).join('');
      body = `
        <div class="hero">
          ${d.image_url ? `<img src="${esc(d.image_url)}" alt="">` : ''}
          <div><div>${esc(t('result'))} · ${esc(L(d.crop))}</div>
            <div class="big">${d.is_healthy ? '✅' : '⚠️'} ${esc(L(d.disease))}</div>
            <div>${esc(t('confidence'))}: <b>${pct(d.confidence)}</b></div>
            ${d.demo_notice ? `<div><b>${esc(L(d.demo_notice))}</b></div>` : ''}</div>
        </div>
        <h2>${esc(t('otherPossibilities'))}</h2><table>${top}</table>
        <h2>🌿 ${esc(t('organic'))}</h2>${ul(L(tr.organic))}
        <h2>🧴 ${esc(t('chemical'))}</h2>${ul(L(tr.chemical))}
        <h2>🛡️ ${esc(t('prevention'))}</h2>${ul(L(tr.prevention))}
        <h2>🔎 ${esc(t('symptoms'))}</h2>${ul(L(tr.symptoms))}
        <h2>❓ ${esc(t('causes'))}</h2>${ul(L(tr.causes))}
        <p class="note">⚠️ <b>${esc(t('safety'))}:</b> ${esc(L(d.safety))}</p>`;
    } else if (kind === 'weather' && state.last.weather) {
      const d = state.last.weather, r = d.risk;
      place = d.place;
      const rows = d.forecast.map(f => `<tr><td>${esc(fmtDay(f.date))}</td><td>${f.condition.icon} ${esc(L(f.condition))}</td>
        <td>${Math.round(f.tmax)}° / ${Math.round(f.tmin)}°</td><td>${f.rain_mm} mm</td><td>${Math.round(f.rh_mean)}%</td></tr>`).join('');
      body = `
        <p class="big">${esc(t('overallRisk'))}: ${esc(t(r.overall))}</p>
        <h2>✅ ${esc(t('whatToDo'))}</h2>${ul(L(r.advice))}
        <h2>${esc(t('fungalRisk'))}: ${esc(t(r.fungal.level))}</h2>${ul(L(r.fungal.reasons))}
        <h2>${esc(t('blightRisk'))}: ${esc(t(r.blight.level))}</h2>${ul(L(r.blight.reasons))}
        <h2>📅 ${esc(t('next7'))}</h2>
        <table><tr><th>${esc(t('thDay'))}</th><th>${esc(t('thWeather'))}</th><th>${esc(t('thTemp'))}</th>
          <th>${esc(t('rain'))}</th><th>${esc(t('humidity'))}</th></tr>${rows}</table>
        <p class="note">${esc(L(r.rules))}</p>`;
    } else if (kind === 'plan' && state.last.plan) {
      const p = state.last.plan, w = p.water, f = p.fertilizer;
      place = p.inputs.place || place;
      const rows = w.days.map(d => `<tr><td>${esc(fmtDay(d.date))}</td><td>${d.rain_mm} mm</td>
        <td>${d.irrigate ? '💧 ' + esc(t('irrigate')) : esc(t('noWater'))}</td>
        <td>${d.irrigate ? num(d.litres) + ' L' : '-'}</td><td>${d.irrigate ? d.pump_hours + ' h' : '-'}</td></tr>`).join('');
      const apps = f.applications.map(a => `<tr><td>${esc(L(a.stage_name))}${a.now ? ' (' + esc(t('applyNow')) + ')' : ''}</td>
        <td>${a.products.map(pr => `${esc(L(pr.name))}: ${pr.kg} kg (${pr.bags} ${esc(t('bags'))})`).join('<br>')}</td>
        <td>₹${num(a.cost_rupees)}</td></tr>`).join('');
      body = `
        <p>${esc(L(p.inputs.crop_name))} · ${p.inputs.acres} ac · ${esc(L(p.inputs.soil_name))} · ${esc(L(p.inputs.stage_name))}</p>
        <p class="big">${esc(t('estSavings'))}: ₹${num(p.savings.total_rupees)}</p>
        <h2>💧 ${esc(t('waterSchedule'))}</h2>
        <table><tr><th>${esc(t('thDay'))}</th><th>${esc(t('rain'))}</th><th>${esc(t('thAction'))}</th>
          <th>${esc(t('thWater'))}</th><th>${esc(t('pumpHours'))}</th></tr>${rows}</table>
        <p>${esc(t('totalWater'))}: <b>${num(w.total_litres)} L</b> · ${esc(t('usualHabit'))}: ${num(w.baseline_litres)} L</p>
        <h2>🌾 ${esc(t('fertPlan'))}</h2>
        ${apps ? `<table><tr><th>${esc(t('growthStage'))}</th><th>${esc(t('thProducts'))}</th><th>${esc(t('cost'))}</th></tr>${apps}</table>` : ''}
        ${ul(L(f.notes))}
        <h2>🟤 ${esc(t('soilTip'))}</h2><p>${esc(L(p.soil_note))}</p>
        <p class="note">${esc(L(p.savings.assumptions))}</p>`;
    }
    return `<div class="report">
      <h1>🌱 KrishiMitra · ${esc(t(REPORT_TITLE[kind]))}</h1>
      <div class="meta">${esc(t('generated'))}: ${esc(now)}${place ? ` · ${esc(t('placeLabel'))}: ${esc(place)}` : ''} · ${esc(location.host)}</div>
      ${body}
      <p class="note">${esc(t('reportNote'))}</p>
    </div>`;
  }

  // ============================================================== INIT ====
  async function init() {
    KM.Layout.init();
    KM.App.init(key => toast(t(key), 'ok'));
    applyI18n();
    showView(location.hash.slice(1) || 'scan');
    try {
      const [options, health] = await Promise.all([api('/api/options'), api('/api/health')]);
      state.options = options;
      state.health = health;
      show($('#demoBanner'), health.model.demo_mode);
      applyI18n();
    } catch (err) {
      toast(err.message);
    }
  }
  init();
})();
