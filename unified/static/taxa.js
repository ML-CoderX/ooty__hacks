function taxonGroup(value) {
  return ({Aves:'Birds', Mammalia:'Mammals', Amphibia:'Amphibians', Insecta:'Insects'})[value] || 'Other';
}

function matchEvidence(rows, labels, group, query) {
  const needle = query.trim().toLowerCase();
  return rows.filter(row => row.predictions.some(({name}) =>
    name.toLowerCase().includes(needle) &&
    (group === 'All' || (group === 'Camera' ? row.kind === 'image' : taxonGroup(labels[name]) === group))
  ));
}

if (typeof document !== 'undefined') (() => {
  const heading = document.querySelector('#evidence .evidence-heading h1');
  if (!heading || document.querySelector('#taxa-open')) return;
  const open = document.createElement('button');
  open.id = 'taxa-open';
  open.textContent = 'Explore species';
  heading.parentElement.classList.add('taxa-heading');
  heading.after(open);
  const style = document.createElement('style');
  style.textContent = `
    .taxa-heading{display:flex;align-items:center;gap:10px 20px;flex-wrap:wrap}
    .taxa-heading .overline{width:100%}
    #taxa-open,#taxa-dialog button{border:0;border-radius:24px;padding:9px 17px;background:var(--moss);color:var(--forest);font-weight:600}
    #taxa-dialog{width:min(94vw,680px);max-height:90dvh;padding:clamp(14px,3vw,28px);background:var(--surface);color:var(--paper);border:1px solid var(--edge);border-radius:18px}
    #taxa-dialog::backdrop{background:#030a08cf}
    #taxa-dialog button{float:right}
    #taxa-dialog h2{font-size:30px}
    #taxa-dialog p{color:var(--muted);margin:10px 0;overflow-wrap:anywhere}
    #taxa-dialog input,#taxa-dialog select{width:100%;min-width:0;background:var(--forest);color:var(--paper);border:1px solid var(--edge);border-radius:7px;padding:10px;font:inherit}
    #taxa-dialog .filters{display:grid;grid-template-columns:2fr 1fr;gap:8px}
    #taxa-dialog :is(img,audio){display:block;width:100%;max-height:30vh;object-fit:contain;margin-top:12px}
    #taxa-dialog li{padding:4px 0}
    #taxa-dialog li:first-child{color:var(--moss);font-weight:600}
    #taxa-dialog li span{float:right;font-variant-numeric:tabular-nums}
    @media(max-width:520px){#taxa-dialog .filters{grid-template-columns:1fr}}
  `;
  document.head.append(style);
  const dialog = document.createElement('dialog');
  dialog.id = 'taxa-dialog';
  dialog.setAttribute('aria-labelledby','taxa-title');
  dialog.innerHTML = `<button>Close</button><h2 id="taxa-title">Explore species</h2>
    <p>FieldPack · Ranked model suggestions and scores. Species identities are unconfirmed.</p>
    <div class="filters"><input autofocus type="search" placeholder="Search species at any rank" aria-label="Search species" id="taxa-query">
    <select id="taxa-group" aria-label="Filter suggestions"></select></div>
    <p role="status"></p><select id="taxa-record" aria-label="FieldPack record" hidden></select>
    <div id="taxa-detail"></div>`;
  document.body.append(dialog);
  const find = s => dialog.querySelector(s);
  const group = find('#taxa-group'), query = find('#taxa-query'), record = find('#taxa-record');
  const status = find('[role=status]'), detail = find('#taxa-detail');
  const base = '/api/runs/fieldpack-v4';
  let rows, labels, camera, matches;
  function clear() {
    find('audio')?.pause();
    detail.replaceChildren();
  }
  function show() {
    clear();
    const row = matches[record.selectedIndex];
    if (!row) return;
    const photo = row.kind === 'image';
    const media = document.createElement(photo ? 'img' : 'audio');
    if (photo) media.alt = 'Camera frame · ' + row.name;
    else { media.controls = true; media.preload = 'metadata'; }
    media.src = base + (photo ? '/image/' : '/play/') + encodeURIComponent(row.id) + '?context=false';
    const caption = document.createElement('p');
    caption.textContent = row.model + ' · ' + row.name + (photo ? '' : ' · ' + row.start + '–' + (row.start + row.duration) + ' s');
    const list = document.createElement('ol');
    for (const {name,score} of row.predictions) {
      const item = document.createElement('li'), value = document.createElement('span');
      value.textContent = score.toFixed(4);
      item.append(value, name);
      list.append(item);
    }
    detail.append(media, caption, list);
  }
  function filter() {
    const needle = query.value.trim().toLowerCase();
    matches = matchEvidence(rows, labels, group.value, needle);
    record.replaceChildren();
    record.hidden = !matches.length;
    status.textContent = matches.length + ' matching records · first suggestion shown in menu';
    if (!matches.length) {
      const names = (group.value === 'Camera' ? camera : Object.keys(labels)).filter(name =>
        name.toLowerCase().includes(needle) && (['Camera','All'].includes(group.value) || taxonGroup(labels[name]) === group.value));
      status.textContent = 'No matching FieldPack suggestions.' + (names.length ?
        ' Model vocabulary only (' + names.length + ') · ' + names.slice(0,12).join(', ') + (names.length > 12 ? '…' : '') : '');
    }
    matches.forEach((row,i) => record.add(new Option(
      (i+1) + ' · ' + (row.kind === 'image' ? 'Camera' : 'Audio') + ' · ' + row.predictions[0].name + ' · ' + row.name + (row.kind === 'image' ? '' : ' @ ' + row.start + ' s'))));
    show();
  }
  dialog.onclose = clear;
  find('button').onclick = () => dialog.close();
  async function get(url) {
    const response = await fetch(url);
    if (!response.ok) throw Error();
    return response.json();
  }
  open.onclick = async () => {
    dialog.showModal();
    if (rows) return filter();
    status.textContent = 'Loading FieldPack…';
    try {
      const [run, data] = await Promise.all([get(base), get('/unified/taxa.json')]);
      camera = data.camera_labels;
      labels = {...data.camera_taxa, ...data.labels};
      rows = run.rows.filter(r => ['audio','image'].includes(r.kind) && r.predictions?.length)
        .sort((a,b) => b.predictions[0].score - a.predictions[0].score);
      group.replaceChildren(...['All','Camera','Mammals','Birds','Amphibians','Insects','Other'].map(g => new Option(g)));
      query.oninput = group.onchange = filter;
      record.onchange = show;
      if (dialog.open) filter();
    } catch {
      rows = null;
      status.textContent = 'FieldPack or species catalog unavailable. Close and reopen to retry.';
    }
  };
})();
