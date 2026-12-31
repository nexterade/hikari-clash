(() => {
  const $ = id => document.getElementById(id);
  const go = $('go'), log = $('log');
  let convert, template, py;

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
    py = await loadPyodide();
    step(82, 'loading YAML library');
    await py.loadPackage('pyyaml');
    step(90, 'loading CLASH engine');
    const files = { 'hikari_converter.py': '../', 'banner.py': '../', 'i18n.py': '../', 'bridge.py': '' };
    for (const [name, dir] of Object.entries(files)) py.FS.writeFile(name, await text(dir + name));
    template = await text('../template/config_v2.2.yaml');
    py.runPython('import sys; sys.path.insert(0, ".")');
    bridge = py.pyimport('bridge');
    convert = bridge.convert;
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

  let result, bridge;
  const val = id => $(id).value;
  const options = () => JSON.stringify({
    ...Object.fromEntries(['sni', 'host', 'providers', 'operator', 'rules', 'mode', 'log-level', 'mixed-port', 'interval', 'secret'].map(k => [k, val(k).trim()])),
    subs: !!val('subs'),
    ...Object.fromEntries(['allow-lan', 'ipv6'].filter(val).map(k => [k, val(k) === 'true']))
  });
  const show = () => paint($('view'), result.files[val('file')]);
  const download = (data, name, type) => {
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([data], { type }));
    a.download = name;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  };

  go.onclick = () => {
    try {
      const proxy = convert(val('links'), template, val('platform'), options());
      result = proxy.toJs({ dict_converter: Object.fromEntries });
      proxy.destroy();
      $('file').replaceChildren(...Object.keys(result.files).map(n => new Option(n, n)));
      show();
      $('out').hidden = false;
      log.textContent = [`${result.count} node(s) converted.`, ...result.errors, ...result.issues].join('\n');
    } catch (e) {
      $('out').hidden = true;
      log.textContent = 'Conversion failed: ' + e.message.trim().split('\n').pop();
    }
  };

  // Any edit makes the shown output stale, so hide it until the next Convert.
  $('tool').addEventListener('input', e => { if (e.target.id !== 'file') $('out').hidden = true; });
  $('file').onchange = show;
  $('save').onclick = () => download(result.files[val('file')], val('file').split('/').pop(), 'text/yaml');
  $('copy').onclick = async e => {
    try { await navigator.clipboard.writeText(result.files[val('file')]); e.target.textContent = 'Copied'; }
    catch { e.target.textContent = 'Copy failed'; }
  };

  $('zip').onclick = async () => {
    const button = $('zip'), label = button.textContent, rules = [], failed = [];
    button.disabled = true;
    try {
      for (const [i, [path, url]] of result.rules.entries()) {
        button.textContent = `Fetching rules ${i + 1}/${result.rules.length}…`;
        try {
          const r = await fetch(url);
          if (!r.ok) throw Error(r.status);
          py.FS.writeFile(`rule-${i}`, new Uint8Array(await r.arrayBuffer()));
          rules.push([path, `rule-${i}`]);
        } catch { failed.push(path); }
      }
      const proxy = bridge.make_zip(JSON.stringify(result.files), JSON.stringify(rules));
      download(proxy.toJs(), `hikari-clash-${val('platform')}.zip`, 'application/zip');
      proxy.destroy();
      if (failed.length) log.textContent += `\nNot bundled (the core will download them): ${failed.join(', ')}`;
    } catch (e) {
      log.textContent = 'ZIP failed: ' + e.message;
    }
    button.disabled = false;
    button.textContent = label;
  };

  boot().catch(e => { go.textContent = 'Engine failed to load'; log.textContent = e.message; });
})();
