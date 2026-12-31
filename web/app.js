(() => {
  const $ = id => document.getElementById(id);
  const go = $('go'), log = $('log');
  let convert, template;

  const text = async url => {
    const r = await fetch(url);
    if (!r.ok) throw Error(`${url}: HTTP ${r.status}`);
    return r.text();
  };

  async function boot() {
    const py = await loadPyodide();
    await py.loadPackage('pyyaml');
    const files = { 'hikari_converter.py': '../', 'banner.py': '../', 'i18n.py': '../', 'bridge.py': '' };
    for (const [name, dir] of Object.entries(files)) py.FS.writeFile(name, await text(dir + name));
    template = await text('../template/config_v2.2.yaml');
    py.runPython('import sys; sys.path.insert(0, ".")');
    convert = py.pyimport('bridge').convert;
    go.disabled = false;
    go.textContent = 'Convert';
  }

  go.onclick = () => {
    try {
      const proxy = convert($('links').value, template, $('platform').value, $('sni').value, $('host').value);
      const r = proxy.toJs({ dict_converter: Object.fromEntries });
      proxy.destroy();
      $('config').textContent = r.config;
      $('provider').textContent = r.provider;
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
