(() => {
  const elements = Object.fromEntries([
    'run', 'status', 'results', 'cohort', 'region', 'site', 'species',
    'columns', 'rows', 'count', 'summary', 'cal-note', 'reset', 'pagination', 'prev', 'next',
  ].map(name => [name, document.getElementById(`ghost-${name}`)]));
  const pageSize = 20;
  const percent = new Intl.NumberFormat(undefined, {style: 'percent', maximumFractionDigits: 1});
  const number = new Intl.NumberFormat();
  let populations = [];
  let waves = [];
  let page = 0;

  function setOptions(select, items, allLabel) {
    const selected = select.value;
    const values = [...new Set(items)].sort();
    select.replaceChildren(new Option(allLabel, ''), ...values.map(value => new Option(value, value)));
    if (values.includes(selected)) select.value = selected;
  }

  function cell(parent, tag, value) {
    const element = document.createElement(tag);
    element.textContent = value;
    parent.append(element);
    return element;
  }

  function filterSelection() {
    return populations.filter(item =>
      (!elements.cohort.value || item.cohort === elements.cohort.value) &&
      (!elements.region.value || item.region === elements.region.value));
  }

  function refreshSites() {
    setOptions(elements.site, filterSelection().map(item => item.site_id), 'All sites');
  }

  function render() {
    const rows = filterSelection().filter(item =>
      (!elements.site.value || item.site_id === elements.site.value) &&
      (!elements.species.value || item.species_id === elements.species.value));
    const pages = Math.max(1, Math.ceil(rows.length / pageSize));
    page = Math.max(0, Math.min(page, pages - 1));
    const first = page * pageSize;
    const fragment = document.createDocumentFragment();
    for (const item of rows.slice(first, first + pageSize)) {
      const row = document.createElement('tr');
      const site = cell(row, 'th', item.site_id);
      site.scope = 'row';
      const location = cell(site, 'span', `${item.region} · ${item.cohort}`);
      location.className = 'ghost-site-context';
      cell(row, 'td', item.species_id);
      for (const probability of item.probabilities) {
        const entry = cell(row, 'td', percent.format(probability));
        entry.className = 'ghost-probability';
        const meter = document.createElement('meter');
        meter.max = 1;
        meter.value = probability;
        meter.setAttribute('aria-hidden', 'true');
        entry.append(meter);
      }
      fragment.append(row);
    }
    if (!rows.length) {
      const empty = document.createElement('tr');
      const message = cell(empty, 'td', 'No matching predictions. Reset filters to see all BLIND sites.');
      message.className = 'ghost-empty';
      message.colSpan = 2 + waves.length;
      fragment.append(empty);
    }
    elements.rows.replaceChildren(fragment);
    elements.count.textContent = rows.length
      ? `${number.format(first + 1)}–${number.format(Math.min(first + pageSize, rows.length))} of ${number.format(rows.length)} site–species pairs`
      : '0 site–species pairs';
    const sites = new Set(rows.map(item => item.site_id)).size;
    const species = new Set(rows.map(item => item.species_id)).size;
    elements.summary.textContent = `${number.format(sites)} ${sites === 1 ? 'site' : 'sites'} · ${number.format(species)} species · ${number.format(rows.length * waves.length)} estimates`;
    elements['cal-note'].hidden = elements.cohort.value === 'BLIND';
    elements.reset.disabled = elements.cohort.value === 'BLIND' &&
      !elements.region.value && !elements.site.value && !elements.species.value;
    elements.pagination.hidden = pages <= 1;
    elements.prev.disabled = page === 0;
    elements.next.disabled = page === pages - 1;
  }

  async function run(method) {
    elements.run.disabled = true;
    elements.results.setAttribute('aria-busy', 'true');
    elements.status.removeAttribute('data-error');
    elements.status.textContent = populations.length ? 'Running occupancy model…' : 'Running the local model. The first run may take about a minute.';
    try {
      const response = await fetch('/api/ghost-population', {method, cache: 'no-store'});
      const result = await response.json();
      if (!response.ok) throw new Error(result.detail || 'Unable to load occupancy predictions.');
      ({populations, waves} = result);
      elements.columns.querySelectorAll('[data-wave]').forEach(column => column.remove());
      for (const wave of waves) {
        const header = cell(elements.columns, 'th', wave);
        header.scope = 'col';
        header.dataset.wave = wave;
      }
      setOptions(elements.region, populations.map(item => item.region), 'All regions');
      setOptions(elements.species, populations.map(item => item.species_id), 'All species');
      refreshSites();
      render();
      elements.results.hidden = false;
      elements.status.textContent = method === 'POST' ? 'Model run complete.' : '';
    } catch (error) {
      elements.status.setAttribute('data-error', '');
      const message = error instanceof Error ? error.message : '';
      elements.status.textContent = message || 'Unable to run the local model.';
    } finally {
      elements.run.disabled = false;
      elements.results.removeAttribute('aria-busy');
    }
  }

  for (const filter of [elements.cohort, elements.region, elements.site, elements.species]) {
    filter.addEventListener('change', () => {
      page = 0;
      if (filter === elements.cohort || filter === elements.region) refreshSites();
      render();
    });
  }
  elements.reset.addEventListener('click', () => {
    elements.cohort.value = 'BLIND';
    elements.region.value = '';
    elements.site.value = '';
    elements.species.value = '';
    page = 0;
    refreshSites();
    render();
    elements.cohort.focus();
  });
  elements.prev.addEventListener('click', () => { page -= 1; render(); });
  elements.next.addEventListener('click', () => { page += 1; render(); });
  elements.run.addEventListener('click', () => run('POST'));
  run('GET');
})();
