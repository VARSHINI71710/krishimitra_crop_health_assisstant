/* KrishiMitra extra features (no libraries needed):
   1. Layout   - two options: 📱 Mobile view / 🖥️ Website view (auto-picked, farmer can switch)
   2. Voice    - read results aloud in Tamil or English (browser speech synthesis)
   3. Share    - phone share sheet (WhatsApp etc.), WhatsApp link as fallback
   4. Report   - print or "Save as PDF" a clean one-page report
   5. App      - install to home screen + offline support (service worker)
   app.js uses these through window.KM. */
(() => {
  'use strict';

  const storeGet = (k, d) => { try { const v = localStorage.getItem(k); return v === null ? d : v; } catch { return d; } };
  const storeSet = (k, v) => { try { v === null ? localStorage.removeItem(k) : localStorage.setItem(k, v); } catch { /* ignore */ } };

  // ------------------------------------------------------------ 1. LAYOUT --
  const DESKTOP_MIN_WIDTH = 900;          // px; wider screens default to Website view
  const DESKTOP_VIEWPORT = 1200;          // virtual width used for Website view on a small phone
  const MOBILE_VIEWPORT = 'width=device-width, initial-scale=1, viewport-fit=cover';
  const layoutListeners = [];

  const Layout = {
    /** 'mobile' | 'desktop' | null (null = choose automatically from screen size) */
    choice() { const c = storeGet('km_layout', null); return c === 'mobile' || c === 'desktop' ? c : null; },
    current() { return document.documentElement.classList.contains('layout-desktop') ? 'desktop' : 'mobile'; },
    autoPick() {
      const w = Math.min(window.innerWidth || 0, (window.screen && window.screen.width) || Infinity);
      return w >= DESKTOP_MIN_WIDTH ? 'desktop' : 'mobile';
    },
    apply() {
      const mode = this.choice() || this.autoPick();
      const html = document.documentElement;
      html.classList.toggle('layout-desktop', mode === 'desktop');
      html.classList.toggle('layout-mobile', mode === 'mobile');
      // "Website view" on a small phone: render the page 1200px wide and let the phone zoom out,
      // like a browser's "Desktop site" option.
      const meta = document.getElementById('viewportMeta');
      const smallScreen = ((window.screen && window.screen.width) || window.innerWidth) < DESKTOP_MIN_WIDTH;
      if (meta) meta.setAttribute('content', mode === 'desktop' && smallScreen ? `width=${DESKTOP_VIEWPORT}` : MOBILE_VIEWPORT);
      document.querySelectorAll('.view-opt').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.layout === mode)));
      layoutListeners.forEach(fn => fn(mode));
      return mode;
    },
    set(mode) { storeSet('km_layout', mode); return this.apply(); },
    onChange(fn) { layoutListeners.push(fn); },
    init() {
      document.querySelectorAll('.view-opt').forEach(b => b.addEventListener('click', () => this.set(b.dataset.layout)));
      let t;
      window.addEventListener('resize', () => { if (!this.choice()) { clearTimeout(t); t = setTimeout(() => this.apply(), 150); } });
      return this.apply();
    },
  };

  // ------------------------------------------------------------- 2. VOICE --
  const synth = window.speechSynthesis;
  const Voice = {
    supported: !!(synth && window.SpeechSynthesisUtterance),
    speaking: false,
    _onDone: null,
    _token: 0,

    /** Voices load asynchronously in Chrome; wait up to 1.5 s for them. */
    ready() {
      if (!this.supported) return Promise.resolve([]);
      const now = synth.getVoices();
      if (now.length) return Promise.resolve(now);
      return new Promise(resolve => {
        const done = () => resolve(synth.getVoices());
        synth.addEventListener ? synth.addEventListener('voiceschanged', done, { once: true }) : (synth.onvoiceschanged = done);
        setTimeout(done, 1500);
      });
    },
    voiceFor(lang) {
      const vs = this.supported ? synth.getVoices() : [];
      const want = lang === 'ta' ? ['ta-in', 'ta'] : ['en-in', 'en-gb', 'en-us', 'en'];
      for (const w of want) {
        const v = vs.find(x => (x.lang || '').toLowerCase().replace('_', '-').startsWith(w));
        if (v) return v;
      }
      return null;
    },
    hasLanguage(lang) { return !!this.voiceFor(lang); },

    /** Speak text sentence by sentence (long single utterances stop early in Chrome). */
    speak(text, lang, onDone) {
      this.stop();
      if (!this.supported || !text) { if (onDone) onDone(); return; }
      const sentences = String(text).replace(/([.!?।])\s+/g, '$1\n').split('\n').map(s => s.trim()).filter(Boolean);
      const voice = this.voiceFor(lang);
      const token = ++this._token;
      this.speaking = true;
      this._onDone = onDone || null;
      const next = i => {
        if (token !== this._token) return;                 // stopped or replaced
        if (i >= sentences.length) { this._finish(); return; }
        const u = new SpeechSynthesisUtterance(sentences[i]);
        u.lang = lang === 'ta' ? 'ta-IN' : 'en-IN';
        if (voice) u.voice = voice;
        u.rate = lang === 'ta' ? 0.9 : 0.95;
        u.onend = () => next(i + 1);
        u.onerror = () => next(i + 1);
        synth.speak(u);
      };
      next(0);
    },
    _finish() {
      this.speaking = false;
      const cb = this._onDone; this._onDone = null;
      if (cb) cb();
    },
    stop() {
      this._token++;
      if (this.supported) synth.cancel();
      if (this.speaking) this._finish();
    },
  };

  // ------------------------------------------------------------- 3. SHARE --
  const Share = {
    /** Returns 'shared' | 'cancelled' | 'whatsapp' */
    async send(title, text) {
      if (navigator.share) {
        try { await navigator.share({ title, text }); return 'shared'; }
        catch (err) { if (err && err.name === 'AbortError') return 'cancelled'; }
      }
      window.open(`https://wa.me/?text=${encodeURIComponent(text)}`, '_blank', 'noopener');
      return 'whatsapp';
    },
  };

  // ------------------------------------------------------------ 4. REPORT --
  const Report = {
    /** Put the report HTML in #printArea, wait for its images, then open the print dialog
        (the farmer can print it or choose "Save as PDF"). */
    async print(html) {
      const area = document.getElementById('printArea');
      area.innerHTML = html;
      const imgs = Array.from(area.querySelectorAll('img'));
      await Promise.all(imgs.map(img => img.complete ? null : new Promise(r => { img.onload = img.onerror = r; setTimeout(r, 3000); })));
      window.print();
    },
  };
  window.addEventListener('afterprint', () => { const a = document.getElementById('printArea'); if (a) a.innerHTML = ''; });

  // --------------------------------------------------- 5. INSTALL / OFFLINE --
  const App = {
    _deferred: null,
    isStandalone() {
      return window.matchMedia('(display-mode: standalone)').matches || window.navigator.standalone === true;
    },
    isIOS() { return /iphone|ipad|ipod/i.test(navigator.userAgent) && !window.MSStream; },
    /** @param {(msgKey:string)=>void} notify  shows a message from i18n */
    init(notify) {
      const btn = document.getElementById('installBtn');
      if ('serviceWorker' in navigator && (location.protocol === 'https:' || location.hostname === 'localhost' || location.hostname === '127.0.0.1')) {
        window.addEventListener('load', () => navigator.serviceWorker.register('/sw.js').catch(() => { /* offline support optional */ }));
      }
      window.addEventListener('beforeinstallprompt', e => {
        e.preventDefault();
        this._deferred = e;
        if (btn) btn.classList.remove('hidden');
      });
      window.addEventListener('appinstalled', () => { if (btn) btn.classList.add('hidden'); notify('installed'); });
      // iPhone/iPad have no install prompt: show the button with instructions instead
      if (btn && this.isIOS() && !this.isStandalone()) btn.classList.remove('hidden');
      if (btn) btn.addEventListener('click', async () => {
        if (this._deferred) {
          this._deferred.prompt();
          try { await this._deferred.userChoice; } catch { /* ignore */ }
          this._deferred = null;
          btn.classList.add('hidden');
        } else if (this.isIOS()) {
          notify('installIOS');
        } else {
          notify('installHelp');
        }
      });

      const banner = document.getElementById('offlineBanner');
      const update = () => { if (banner) banner.classList.toggle('hidden', navigator.onLine); };
      window.addEventListener('online', update);
      window.addEventListener('offline', update);
      update();
    },
  };

  window.KM = { Layout, Voice, Share, Report, App };
})();
