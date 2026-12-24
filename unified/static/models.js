(() => {
  const root = document.getElementById('model-status');
  if (!root) return;
  const add = (tag, text, parent = root) => {
    const el = document.createElement(tag);
    el.textContent = text;
    parent.append(el);
    return el;
  };
  const get = async (url) => {
    const response = await fetch(url);
    if (!response.ok) throw new Error('Unavailable');
    return response.json();
  };
  get('/api/unified/models').then((data) => {
    root.replaceChildren();
    if (data.state === 'absent') {
      root.textContent = 'Local inference · BirdNET+ / SpeciesNet / DINOv2';
      return;
    }
    if (data.state !== 'ready') {
      root.textContent = 'Experimental validation heads unavailable · Local inference remains active';
      return;
    }
    add('span', 'Experimental validation · ');
    for (const [key, label] of [['western_ghats', 'Western Ghats'], ['esc50', 'ESC-50']]) {
      const v = data.validation[key];
      add('span', `${label} top 1 ${v.top1_hits}/${v.queries}, top 5 ${v.top5_hits}/${v.queries} · `);
    }
    const button = add('button', 'Inspect an audio example');
    button.type = 'button';
    const detail = add('span', '');
    button.addEventListener('click', async () => {
      button.disabled = true;
      try {
        const discovery = await get('/api/discovery');
        const row = Object.values(discovery.rows || {}).find(r => r.kind === 'audio' && !r.flag && r.status !== 'ambiguous');
        if (!row) throw new Error('No usable audio');
        const result = await get('/api/unified/models/' + encodeURIComponent(row.id));
        detail.textContent = ` ${row.name} · BirdNET window ${result.baseline_window.map(p => p.name).join(', ')} · ` +
          `Western Ghats window ${result.experimental.western_ghats.map(p => `${p.class} (${p.cosine.toFixed(2)})`).join(', ')} · ` +
          `ESC-50 pooled clip ${result.experimental.esc50.map(p => `${p.class} (${p.cosine.toFixed(2)})`).join(', ')}`;
      } catch (_) {
        detail.textContent = ' No usable audio example is available.';
      } finally {
        button.disabled = false;
      }
    });
  }).catch(() => { root.textContent = 'Local inference · BirdNET+ / SpeciesNet / DINOv2'; });
})();
