(() => {
  const elements = Object.fromEntries([
    'run', 'status', 'results', 'cohort', 'region', 'site', 'species',
    'columns', 'rows', 'count', 'pagination', 'prev', 'next',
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

  function cell(row, tag, value) {
    const element = document.createElement(tag);
    element.textContent = value;
    row.append(element);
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
      cell(row, 'th', item.site_id).scope = 'row';
      cell(row, 'td', item.region);
      cell(row, 'td', item.cohort);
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
      cell(empty, 'td', 'No predictions match these filters.').colSpan = 4 + waves.length;
      fragment.append(empty);
    }
    elements.rows.replaceChildren(fragment);
    elements.count.textContent = rows.length
      ? `${number.format(first + 1)}–${number.format(Math.min(first + pageSize, rows.length))} of ${number.format(rows.length)} site–species pairs`
      : '0 site–species pairs';
    elements.pagination.hidden = pages <= 1;
    elements.prev.disabled = page === 0;
    elements.next.disabled = page === pages - 1;
  }

  async function run(method) {
    elements.run.disabled = true;
    elements.results.setAttribute('aria-busy', 'true');
    elements.status.removeAttribute('data-error');
    elements.status.textContent = 'Running occupancy model…';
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
      elements.status.textContent = '';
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
      refreshSites();
      render();
    });
  }
  elements.prev.addEventListener('click', () => { page -= 1; render(); });
  elements.next.addEventListener('click', () => { page += 1; render(); });
  elements.run.addEventListener('click', () => run('POST'));
  run('GET');
})();
