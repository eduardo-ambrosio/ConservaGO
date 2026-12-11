import {number, escapeHTML as safe} from '../shared/format.js';

function parseCsv(text) {
  const lines = text.trim().split(/\r?\n/);
  const parseLine = line => {
    const fields = [];
    let value = '', quoted = false;
    for (let i = 0; i < line.length; i++) {
      const char = line[i];
      if (char === '"' && line[i + 1] === '"' && quoted) { value += '"'; i++; }
      else if (char === '"') quoted = !quoted;
      else if (char === ',' && !quoted) { fields.push(value); value = ''; }
      else value += char;
    }
    fields.push(value);
    return fields;
  };
  const headers = parseLine(lines.shift());
  return lines.filter(Boolean).map(line => Object.fromEntries(parseLine(line).map((value, index) => [headers[index], value])));
}

export async function initForecast() {
  const table = document.getElementById('forecast-result');
  const panel = document.getElementById('forecast-2026');
  try {
    const [forecastResponse, historyResponse] = await Promise.all([
      fetch('data/vegetation_forecast_2026_v2.csv'),
      fetch('data/vegetation-data.json'),
    ]);
    if (!forecastResponse.ok) throw new Error('Arquivo de estimativas não encontrado');
    if (!historyResponse.ok) throw new Error('Arquivo de dados observados não encontrado');
    const history = await historyResponse.json();
    const rows = parseCsv(await forecastResponse.text()).map(row => ({
      ...row,
      prediction_pct: Number(row.prediction_pct),
      prediction_ha: Number(row.prediction_ha),
    })).filter(row => Number.isFinite(row.prediction_pct) && Number.isFinite(row.prediction_ha))
      .sort((a, b) => b.prediction_pct - a.prediction_pct || a.name.localeCompare(b.name, 'pt-BR'));
    if (!rows.length) throw new Error('Arquivo de estimativas vazio');

    const latestObserved = id => history.filter(row => row.id === id && Number(row.year) < 2026)
      .sort((a, b) => Number(b.year) - Number(a.year))[0];
    const renderSelected = row => {
      const observed = latestObserved(row.id);
      document.getElementById('forecast-unit-name').textContent = row.name;
      document.getElementById('forecast-observed-year').textContent = observed ? String(observed.year) : 'sem dado';
      document.getElementById('forecast-observed-area').textContent = observed ? `${number(observed.native_vegetation_ha, 1)} ha` : '—';
      document.getElementById('forecast-observed-percent').textContent = observed ? `${number(100 * observed.native_vegetation_ha / observed.boundary_ha, 2)}% da área total` : 'Não disponível';
      document.getElementById('forecast-area').textContent = `${number(row.prediction_ha, 1)} ha`;
      document.getElementById('forecast-percent').textContent = `${number(row.prediction_pct, 2)}% da área total`;
      const deltaHa = observed ? row.prediction_ha - observed.native_vegetation_ha : null;
      const deltaPp = observed ? row.prediction_pct - (100 * observed.native_vegetation_ha / observed.boundary_ha) : null;
      document.getElementById('forecast-delta-ha').textContent = deltaHa === null ? '—' : `${deltaHa > 0 ? '+' : ''}${number(deltaHa, 1)} ha`;
      document.getElementById('forecast-delta-pp').textContent = deltaPp === null ? 'Comparação indisponível' : `${deltaPp > 0 ? '+' : ''}${number(deltaPp, 2)} p.p. (pontos percentuais)`;
      table.querySelectorAll('tr[data-unit]').forEach(tr => tr.classList.toggle('selected', tr.dataset.unit === row.id));
    };
    table.innerHTML = rows.map(row => {
      const observed = latestObserved(row.id);
      const observedText = observed ? `${number(observed.native_vegetation_ha, 1)} ha · ${number(100 * observed.native_vegetation_ha / observed.boundary_ha, 2)}%` : 'Sem dado';
      return `<tr data-unit="${safe(row.id)}" tabindex="0" aria-label="Selecionar ${safe(row.name)}"><th scope="row">${safe(row.name)}</th><td>${safe(row.sphere)}</td><td class="numeric">${observedText}</td><td class="numeric"><strong>${number(row.prediction_ha, 1)} ha · ${number(row.prediction_pct, 2)}%</strong></td></tr>`;
    }).join('');
    const select = id => {
      const row = rows.find(item => item.id === id);
      if (!row) return;
      renderSelected(row);
      document.dispatchEvent(new CustomEvent('unit:select', {detail: {id: row.id}}));
    };
    table.addEventListener('click', event => {
      const tr = event.target.closest('tr[data-unit]');
      if (tr) select(tr.dataset.unit);
    });
    table.addEventListener('keydown', event => {
      if ((event.key === 'Enter' || event.key === ' ') && event.target.matches('tr[data-unit]')) {
        event.preventDefault(); select(event.target.dataset.unit);
      }
    });
    document.addEventListener('unit:select', event => select(event.detail.id));
    renderSelected(rows[0]);
    panel.dataset.loaded = 'true';
  } catch (error) {
    console.error('Falha ao carregar estimativas de vegetação:', error);
    document.getElementById('forecast-unit-name').textContent = 'Estimativa indisponível';
    document.getElementById('forecast-observed-year').textContent = '—';
    document.getElementById('forecast-observed-area').textContent = '—';
    document.getElementById('forecast-observed-percent').textContent = '—';
    document.getElementById('forecast-area').textContent = '—';
    document.getElementById('forecast-percent').textContent = '—';
    document.getElementById('forecast-delta-ha').textContent = '—';
    document.getElementById('forecast-delta-pp').textContent = '—';
    table.innerHTML = '<tr><td colspan="4">Não foi possível carregar as estimativas. Verifique se o arquivo de dados está publicado junto com a aplicação.</td></tr>';
  }
}
