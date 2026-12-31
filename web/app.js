(() => {
  const $ = id => document.getElementById(id);
  const go = $('go'), log = $('log');
  let convert, template;

  const text = async url => {
    const r = await fetch(url);
    if (!r.ok) throw Error(`${url}: HTTP ${r.status}`);
    return r.text();
  };

  const step = (p, msg) => {
    p = Math.floor(p);
    $('bar').firstChild.style.width = p + '%';
    $('bar').setAttribute('aria-valuenow', p);
    $('pct').textContent = `${p}% · ${msg}`;
    go.textContent = `Loading engine… ${p}%`;
  };

  // Download the two big runtime files first so their bytes can be counted.
  // Sizes are approximate; loadPyodide then reads them from the browser cache.
  async function prefetch() {
    const base = 'https://cdn.jsdelivr.net/pyodide/v0.26.4/full/';
    const parts = [['pyodide.asm.wasm', 10e6], ['python_stdlib.zip', 2.3e6]];
    const total = parts.reduce((n, p) => n + p[1], 0);
    let done = 0;
    for (const [name, size] of parts) {
      const reader = (await fetch(base + name)).body.getReader();
      let got = 0;
      for (let c = await reader.read(); !c.done; c = await reader.read()) {
        got += c.value.length;
        step((done + Math.min(got, size)) / total * 70, 'downloading Python runtime');
      }
      done += size;
    }
  }

  async function boot() {
    await prefetch().catch(() => {});  // progress only: loadPyodide reports real failures
    step(70, 'starting Python');
    const py = await loadPyodide();
    step(82, 'loading YAML library');
    await py.loadPackage('pyyaml');
    step(90, 'loading CLASH engine');
    const files = { 'hikari_converter.py': '../', 'banner.py': '../', 'i18n.py': '../', 'bridge.py': '' };
    for (const [name, dir] of Object.entries(files)) py.FS.writeFile(name, await text(dir + name));
    template = await text('../template/config_v2.2.yaml');
    py.runPython('import sys; sys.path.insert(0, ".")');
    convert = py.pyimport('bridge').convert;
    step(100, 'ready');
    go.disabled = false;
    go.textContent = 'Convert';
  }

  // YAML highlight: escape first, then wrap comments, keys and values.
  const paint = (el, yaml) => {
    el.innerHTML = yaml.replace(/&/g, '&amp;').replace(/</g, '&lt;')
      .replace(/^(\s*#.*)$|^(\s*(?:- )?)([^:\n]+:)(?= |$)(.*)$/gm, (m, com, pad, key, val) =>
        com ? `<s>${com}</s>` : `${pad}<b>${key}</b><u>${val}</u>`);
  };

  go.onclick = () => {
    try {
      const proxy = convert($('links').value, template, $('platform').value, $('sni').value, $('host').value);
      const r = proxy.toJs({ dict_converter: Object.fromEntries });
      proxy.destroy();
      paint($('config'), r.config);
      paint($('provider'), r.provider);
      $('out').hidden = false;
      log.textContent = [`${r.count} node(s) converted.`, ...r.errors, ...r.issues].join('\n');
    } catch (e) {
      $('out').hidden = true;
      log.textContent = 'Conversion failed: ' + e.message;
    }
  };

  document.addEventListener('click', async e => {
    const { copy, save, name } = e.target.dataset;
    if (copy) {
      try { await navigator.clipboard.writeText($(copy).textContent); e.target.textContent = 'Copied'; }
      catch { e.target.textContent = 'Copy failed'; }
    }
    if (save) {
      const a = document.createElement('a');
      a.href = URL.createObjectURL(new Blob([$(save).textContent], { type: 'text/yaml' }));
      a.download = name;
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 1000);
    }
  });

  boot().catch(e => { go.textContent = 'Engine failed to load'; log.textContent = e.message; });
})();
