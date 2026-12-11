import {initContours} from './features/contours.js?v=11';
import {initCatalog} from './features/catalog.js?v=11';
import {initMonitoring} from './features/monitoring.js?v=11';
import {initComparison} from './features/vegetation.js?v=11';
import {initForecast} from './features/forecast.js?v=11';
import {initAnalysisTabs} from './features/analysis-tabs.js?v=11';

import {initMap} from './features/map.js?v=11';

const report = (area, error) => {
  console.error(`Falha ao iniciar ${area}:`, error);
  const status = document.getElementById('map-status');
  if (status) status.textContent = `Falha ao iniciar ${area}. Consulte o console do navegador.`;
};

initAnalysisTabs();

let navigate = () => {};
try { ({navigate} = initCatalog(window.DATA)); } catch (error) { report('a navegação', error); }
try { initMonitoring(window.IMPACT, navigate); } catch (error) { report('o monitoramento', error); }
try { initComparison(); } catch (error) { report('a série de vegetação', error); }
try { initForecast(); } catch (error) { report('as estimativas de vegetação', error); }
try { initMap(window.IMPACT); } catch (error) { report('o mapa', error); }
void initContours();
