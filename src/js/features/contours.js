import {escapeHTML as safe} from '../shared/format.js';

const styles = {
  observada: {color: '#475569', fillOpacity: .17, weight: 1},
  contorno: {color: '#1d4ed8', fill: false, weight: 2},
  ganho: {color: '#15803d', fillOpacity: .66, weight: 1.5},
  perda: {color: '#b91c1c', fillOpacity: .66, weight: 1.5},
  cenario: {color: '#a16207', fill: false, weight: 2},
};

export async function initContours() {
  const L = window.L;
  const select = document.querySelector('#contours-unit');
  const host = document.querySelector('#contours-map');
  const status = document.querySelector('#contours-status');
  const filters = [...document.querySelectorAll('[data-contour-layer]')];
  const fetchJSON = async url => {
    const response = await fetch(url);
    if (!response.ok) throw new Error(url);
    return response.json();
  };
  let boundaries, index, map, outline, overlay, version = 0;
  let currentLayers = {};
  function render() {
    overlay.clearLayers();
    for (const input of filters) {
      const key = input.dataset.contourLayer;
      input.disabled = !currentLayers[key];
      if (input.checked && currentLayers[key]) {
        L.geoJSON(currentLayers[key], {style: styles[key], interactive: false}).addTo(overlay);
      }
    }
  }
  async function show() {
    const request = ++version;
    const id = select.value;
    const unit = boundaries.find(item => item.properties.id === id);
    outline.clearLayers();
    outline.addData(unit);
    map.fitBounds(outline.getBounds(), {padding: [20, 20], maxZoom: 16});
    currentLayers = {};
    render();
    const entry = index[id];
    if (!entry?.camadas.length) {
      status.textContent = 'Limite disponível. Sem estimativa espacial para esta unidade.';
      return;
    }
    status.textContent = 'Carregando a cobertura da unidade…';
    try {
      const data = await fetchJSON('data/contornos/' + encodeURIComponent(id.replace(':', '_')) + '.json');
      if (request !== version) return;
      currentLayers = data;
      render();
      status.textContent = entry.situacao === 'Somente cenário exploratório'
        ? 'Cenário exploratório. A posição das mudanças teve evidência insuficiente no teste histórico.'
        : 'Previsão espacial preliminar. A localização dos ganhos e perdas tem incerteza.';
    } catch {
      if (request === version) status.textContent = 'Não foi possível carregar a cobertura. Troque de unidade ou recarregue a página.';
    }
  }
  try {
    const [geometry, entries] = await Promise.all([
      fetchJSON('data/map/boundaries.geojson'),
      fetchJSON('data/contornos/indice.json'),
    ]);
    boundaries = [...geometry.units.features].sort((a, b) =>
      a.properties.name.localeCompare(b.properties.name, 'pt-BR'));
    index = entries;
    for (const {properties: {id, name}} of boundaries) select.add(new Option(name, id));
    select.value = 'uc_estaduais:21';
    map = L.map(host, {preferCanvas: true, scrollWheelZoom: false, maxZoom: 18});
    map.attributionControl.addAttribution('Cobertura observada: MapBiomas · Coleção 11');
    L.control.scale({imperial: false}).addTo(map);
    overlay = L.layerGroup().addTo(map);
    outline = L.geoJSON(null, {style: {color: '#334155', weight: 2, fill: false}, onEachFeature(feature, layer) {
      layer.bindTooltip(safe(feature.properties.name));
    }}).addTo(map);
    new ResizeObserver(() => map.invalidateSize({pan: false})).observe(host);
    select.disabled = false;
    select.addEventListener('change', show);
    window.addEventListener('analysis:shown', event => { if (event.detail?.view === 'map') requestAnimationFrame(() => { map.invalidateSize({pan: false}); show(); }); });
    for (const filter of filters) filter.addEventListener('change', render);
    await show();
  } catch {
    status.textContent = 'Não foi possível abrir o mapa de vegetação. Recarregue a página.';
  }
}

