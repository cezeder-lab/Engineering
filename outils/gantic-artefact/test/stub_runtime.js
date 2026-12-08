// Fake claude.ai runtime injected before the page loads (test only).
(() => {
  const KEY = '__stubdb';
  const cfg = window.__STUB_CFG || {};
  if (cfg.seed && localStorage.getItem(KEY) === null) localStorage.setItem(KEY, JSON.stringify(cfg.seed));
  const load = () => JSON.parse(localStorage.getItem(KEY) || '{}');
  const save = (o) => localStorage.setItem(KEY, JSON.stringify(o));
  const clone = (v) => (v === undefined ? undefined : JSON.parse(JSON.stringify(v)));
  window.__dbLog = [];
  window.__dlLog = [];
  const SEG = /^[A-Za-z0-9_\-.~:@+]+$/;
  const check = (path, evenSegments) => {
    const parts = path.split('/');
    if (parts.some((p) => !SEG.test(p)) || (parts.length % 2 === 0) !== evenSegments) {
      throw { code: 'invalid_argument', message: 'bad path ' + path };
    }
  };
  const tick = () => new Promise((r) => setTimeout(r, 5));
  const failRead = () => {
    if (cfg.mode === 'failget') throw { code: 'unavailable', message: 'stub read failure' };
  };
  const doc = (path) => {
    check(path, true);
    return {
      async get() {
        await tick(); failRead();
        const d = load()[path];
        return { exists: d !== undefined, data: () => clone(d) };
      },
      async set(obj) {
        await tick();
        const s = JSON.stringify(obj);
        if (s.length > 256 * 1024) throw { code: 'invalid_argument', message: 'document too large' };
        const all = load(); all[path] = JSON.parse(s); save(all);
        window.__dbLog.push({ op: 'set', path, t: Date.now() });
      },
      async update(obj) {
        await tick();
        const all = load();
        if (all[path] === undefined) throw { code: 'not_found', message: 'no document' };
        all[path] = { ...all[path], ...clone(obj) }; save(all);
        window.__dbLog.push({ op: 'update', path, t: Date.now() });
      },
      async delete() {
        await tick();
        const all = load(); delete all[path]; save(all);
        window.__dbLog.push({ op: 'delete', path, t: Date.now() });
      },
    };
  };
  const collection = (path) => {
    check(path, false);
    return {
      async get() {
        await tick(); failRead();
        const all = load();
        const depth = path.split('/').length + 1;
        const docs = Object.keys(all)
          .filter((k) => k.startsWith(path + '/') && k.split('/').length === depth)
          .map((k) => ({ id: k.split('/').pop(), exists: true, data: () => clone(all[k]) }));
        return { docs, size: docs.length, empty: docs.length === 0 };
      },
    };
  };
  const db = { doc, collection };
  const downloads = {
    save: async ({ filename }) => { window.__dlLog.push(filename); return { status: 'saved' }; },
  };
  window.claude = {
    use: (name) =>
      new Promise((resolve) =>
        setTimeout(() => {
          if (name === 'db') resolve(cfg.mode === 'nulldb' ? null : db);
          else if (name === 'downloads') resolve(downloads);
          else resolve(null);
        }, 20),
      ),
  };
})();
