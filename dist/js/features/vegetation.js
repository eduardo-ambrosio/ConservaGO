import {number, escapeHTML as safe} from '../shared/format.js';

export async function initVegetation() {
  const unitSelect = document.getElementById('vegetation-unit');
  const yearSelect = document.getElementById('vegetation-year');
  const chart = document.getElementById('vegetation-chart');
  const context = document.getElementById('vegetation-context');
  try {
    const response = await fetch('data/vegetation-data.json');
    if (!response.ok) throw new Error('Dados não encontrados');
    const rows = await response.json();
    const units = [...new Map(rows.map(row => [row.id, {id: row.id, name: row.name}])).values()]
      .sort((a, b) => a.name.localeCompare(b.name, 'pt-BR'));
    const years = [...new Set(rows.map(row => Number(row.year)))].sort((a, b) => a - b);
    unitSelect.replaceChildren(...units.map(unit => new Option(unit.name, unit.id)));
    yearSelect.replaceChildren(...years.map(year => new Option(String(year), String(year))));
    yearSelect.value = String(years.at(-1));

    const render = () => {
      const series = rows.filter(row => row.id === unitSelect.value).sort((a, b) => a.year - b.year);
      const selectedYear = Number(yearSelect.value);
      const point = series.find(row => Number(row.year) === selectedYear);
      if (!point || !series.length) return;
      const pct = row => 100 * row.native_vegetation_ha / row.boundary_ha;
      const start = pct(series[0]);
      const current = pct(point);
      document.getElementById('vegetation-current').textContent = `${number(point.native_vegetation_ha, 1)} ha`;
      document.getElementById('vegetation-percent').textContent = `${number(current, 1)}%`;
      const delta = current - start;
      document.getElementById('vegetation-change').textContent = `${delta > 0 ? '+' : ''}${number(delta, 1)} p.p.`;

      const width = 760, height = 230, pad = {top: 20, right: 24, bottom: 40, left: 54};
      const values = series.map(pct), min = Math.max(0, Math.floor(Math.min(...values) / 10) * 10 - 5), max = Math.min(100, Math.ceil(Math.max(...values) / 10) * 10 + 5);
      const x = year => pad.left + (year - years[0]) / (years.at(-1) - years[0]) * (width - pad.left - pad.right);
      const y = value => height - pad.bottom - (value - min) / Math.max(1, max - min) * (height - pad.top - pad.bottom);
      const path = series.map((row, index) => `${index ? 'L' : 'M'}${x(Number(row.year)).toFixed(1)},${y(pct(row)).toFixed(1)}`).join(' ');
      const area = `${path} L${x(years.at(-1))},${height-pad.bottom} L${x(years[0])},${height-pad.bottom} Z`;
      const ticks = [min, Math.round((min + max) / 2), max];
      chart.innerHTML = `<svg viewBox="0 0 ${width} ${height}" role="img" aria-label="Percentual de vegetação nativa de ${years[0]} a ${years.at(-1)}"><defs><linearGradient id="veg-fill" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="#4d8b58" stop-opacity=".25"/><stop offset="1" stop-color="#4d8b58" stop-opacity=".02"/></linearGradient></defs>${ticks.map(t => `<g><line x1="${pad.left}" x2="${width-pad.right}" y1="${y(t)}" y2="${y(t)}" stroke="#e3e9e1"/><text x="${pad.left-9}" y="${y(t)+4}" text-anchor="end">${number(t,0)}%</text></g>`).join('')}<path d="${area}" fill="url(#veg-fill)"/><path d="${path}" fill="none" stroke="#39764a" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/><line x1="${x(selectedYear)}" x2="${x(selectedYear)}" y1="${pad.top}" y2="${height-pad.bottom}" stroke="#b36e35" stroke-dasharray="4 4"/><circle cx="${x(selectedYear)}" cy="${y(current)}" r="5" fill="#b36e35"/><text x="${pad.left}" y="${height-10}">${years[0]}</text><text x="${width-pad.right}" y="${height-10}" text-anchor="end">${years.at(-1)}</text><text x="${x(selectedYear)}" y="${height-10}" text-anchor="middle">${selectedYear}</text></svg>`;
      context.textContent = `MapBiomas: cobertura nativa em ${selectedYear}. A classe foi somada em hectares e dividida pela área do limite da unidade. A série é histórica; a linha não representa previsão.`;
    };
    unitSelect.addEventListener('change', render);
    yearSelect.addEventListener('change', render);
    document.addEventListener('unit:select', event => {if (units.some(unit => unit.id === event.detail.id)) {unitSelect.value = event.detail.id; render();}});
    render();
  } catch {
    chart.textContent = 'Não foi possível carregar a série histórica de vegetação.';
  }
}


export async function initComparison(impact = window.IMPACT) {
  const selectA = document.getElementById('compare-unit-a');
  const selectB = document.getElementById('compare-unit-b');
  const chartType = document.getElementById('compare-chart-type');
  const metricSelect = document.getElementById('compare-metric');
  const chart = document.getElementById('comparison-chart');
  if (!selectA || !selectB || !chart) return;
  const colors = ['#28734a', '#3979b8'];
  const fmt = value => number(Math.abs(value) >= 1000 ? value : value, Math.abs(value) >= 1000 ? 0 : 1);
  const dataText = value => Number.isFinite(value) ? `${fmt(value)}${metricSelect.value === 'percent' ? '%' : ' ha'}` : 'Sem dado';
  const metricValue = row => metricSelect.value === 'percent'
    ? 100 * Number(row.native_vegetation_ha) / Number(row.boundary_ha)
    : Number(row.native_vegetation_ha);
  function axesSvg({w, h, pad, min, max, ticks, labelX}) {
    const y = value => h - pad.b - (value - min) / Math.max(1e-9, max - min) * (h - pad.t - pad.b);
    const suffix = chartType.value === 'change' ? (metricSelect.value === 'percent' ? ' p.p.' : ' ha') : (metricSelect.value === 'percent' ? '%' : '');
    return {y, grid: ticks.map(t => `<g><line x1="${pad.l}" x2="${w-pad.r}" y1="${y(t)}" y2="${y(t)}" stroke="#e3e9e1"/><text x="${pad.l-9}" y="${y(t)+4}" text-anchor="end">${fmt(t)}${suffix}</text></g>`).join(''), zero: min < 0 && max > 0 ? `<line x1="${pad.l}" x2="${w-pad.r}" y1="${y(0)}" y2="${y(0)}" stroke="#738278" stroke-width="1.5"/>` : ''};
  }
  function legend(labels) {
    return `<g>${labels.map((item, i) => `<g transform="translate(${230 + i * 165},0)"><line x1="0" x2="20" y1="0" y2="0" stroke="${item.color}" stroke-width="3"/><text x="27" y="4">${item.label}</text></g>`).join('')}</g>`;
  }
  function lineChart(years, series, title) {
    const values = series.flatMap(s => s.values.filter(Number.isFinite));
    if (!values.length) return '<p>Não há dados suficientes para este gráfico.</p>';
    const minValue = Math.min(...values), maxValue = Math.max(...values);
    const min = metricSelect.value === 'percent' ? Math.max(0, Math.floor(minValue / 10) * 10 - 5) : Math.max(0, Math.floor(minValue / Math.max(1, maxValue) * 5) * Math.max(1, maxValue) / 5);
    const max = Math.max(min + 1, metricSelect.value === 'percent' ? Math.min(100, Math.ceil(maxValue / 10) * 10 + 5) : maxValue * 1.08);
    const w=760,h=330,pad={l:65,r:24,t:44,b:56};
    const x=i=>pad.l+i/Math.max(1,years.length-1)*(w-pad.l-pad.r);
    const {y,grid}=axesSvg({w,h,pad,min,max,ticks:[min,(min+max)/2,max]});
    const paths=series.map(item=>{
      let started=false;
      const d=item.values.map((v,i)=>{if(!Number.isFinite(v)){started=false;return '';}const part=`${started?'L':'M'}${x(i).toFixed(1)},${y(v).toFixed(1)}`;started=true;return part;}).join(' ');
      const dots=item.values.map((v,i)=>Number.isFinite(v)?`<circle cx="${x(i)}" cy="${y(v)}" r="3" fill="${item.color}"><title>${years[i]} · ${dataText(v)}</title></circle>`:'').join('');
      return `<path d="${d}" fill="none" stroke="${item.color}" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>${dots}`;
    }).join('');
    const labelIndexes=[...new Set([0,Math.floor((years.length-1)/2),years.length-1])];
    chart.innerHTML=`<svg viewBox="0 0 ${w} ${h}" role="img" aria-label="${title}">${grid}${paths}${labelIndexes.map(i=>`<text x="${x(i)}" y="${h-26}" text-anchor="middle">${years[i]}</text>`).join('')}${legend(series.map((s,i)=>({label:`Área ${i?'B':'A'}`,color:s.color})).map((l,i)=>({...l,x:0})))}</svg>`;
  }
  function barChart(categories, datasets, title, signed=false) {
    const values=datasets.flatMap(d=>d.values.filter(Number.isFinite));
    if(!values.length){chart.innerHTML='<p>Não há dados disponíveis para as duas áreas neste período.</p>';return;}
    const low=signed?Math.min(0,...values):0, high=Math.max(0,...values);
    const spread=Math.max(1e-9,high-low), min=signed?low-spread*.12:0, max=high+spread*.16||1;
    const w=760,h=340,pad={l:72,r:22,t:48,b:70};
    const slot=(w-pad.l-pad.r)/categories.length, groupWidth=Math.min(112,slot*.7), barWidth=groupWidth/datasets.length;
    const xCenter=i=>pad.l+slot*(i+.5);
    const ticks=[min,(min+max)/2,max];
    const {y,grid,zero}=axesSvg({w,h,pad,min,max,ticks});
    const bars=categories.map((category,i)=>datasets.map((dataset,j)=>{
      const value=dataset.values[i]; if(!Number.isFinite(value)) return '';
      const x=xCenter(i)-groupWidth/2+j*barWidth+barWidth*.12, bw=barWidth*.76, base=y(0), top=y(value), rectY=Math.min(top,base), rectH=Math.max(1,Math.abs(base-top));
      const label=`${fmt(value)}${signed?(metricSelect.value==='percent'?' p.p.':' ha'):(metricSelect.value==='percent'?'%':' ha')}`;
      return `<rect x="${x}" y="${rectY}" width="${bw}" height="${rectH}" rx="3" fill="${dataset.color}" opacity="${dataset.opacity??1}"><title>${category}: ${dataset.label} · ${label}</title></rect><text x="${x+bw/2}" y="${value>=0?rectY-7:rectY+rectH+15}" text-anchor="middle">${fmt(value)}</text>`;
    }).join('')+`<text x="${xCenter(i)}" y="${h-34}" text-anchor="middle">${category}</text>`).join('');
    const legendParts=datasets.map((d,i)=>`<g transform="translate(${180+i*195},0)"><rect x="0" y="-9" width="13" height="13" rx="2" fill="${d.color}" opacity="${d.opacity??1}"/><text x="20" y="2">${d.label}</text></g>`).join('');
    chart.innerHTML=`<svg viewBox="0 0 ${w} ${h}" role="img" aria-label="${title}">${grid}${zero}${bars}<g>${legendParts}</g></svg>`;
  }
  function setText(id,text){document.getElementById(id).textContent=text;}
  function appendTable(rows){
    const body=document.getElementById('compare-summary-table'); body.replaceChildren();
    for(const [label,a,b] of rows){const tr=document.createElement('tr'); for(const value of [label,a,b]){const td=document.createElement('td');td.textContent=value;tr.append(td);}body.append(tr);}
  }
  try {
    const [historyResponse, forecastResponse] = await Promise.all([
      fetch('data/vegetation-data.json'), fetch('data/vegetation_forecast_2026_v2.csv')
    ]);
    if(!historyResponse.ok) throw new Error('Série de vegetação indisponível');
    const history=await historyResponse.json();
    const forecastRows=forecastResponse.ok ? (await forecastResponse.text()).trim().split(/\r?\n/).slice(1).map(line=>{const c=line.split(',');return {id:c[0],pct:Number(c[5]),ha:Number(c[6])};}) : [];
    const forecasts=new Map(forecastRows.filter(x=>Number.isFinite(x.pct)&&Number.isFinite(x.ha)).map(x=>[x.id,x]));
    const units=[...new Map(history.map(row=>[row.id,{id:row.id,name:row.name}])).values()].sort((a,b)=>a.name.localeCompare(b.name,'pt-BR'));
    for(const unit of units){selectA.add(new Option(unit.name,unit.id));selectB.add(new Option(unit.name,unit.id));}
    selectA.value=units[0]?.id??''; selectB.value=units.find(unit=>unit.id!==selectA.value)?.id??selectA.value;
    const years=[...new Set(history.map(row=>Number(row.year)))].sort((a,b)=>a-b);
    const prodesYears=Object.keys(impact?.datasets?.deforestation??{}).filter(year=>/^\d{4}$/.test(year)&&Number(year)>=2013).sort((a,b)=>Number(a)-Number(b));
    const byUnit=new Map((impact?.units??[]).map(unit=>[unit.id,unit]));
    const latestFor=id=>history.filter(row=>row.id===id).sort((a,b)=>Number(b.year)-Number(a.year))[0];
    const seriesFor=id=>history.filter(row=>row.id===id).sort((a,b)=>Number(a.year)-Number(b.year));
    const pct=row=>100*Number(row.native_vegetation_ha)/Number(row.boundary_ha);
    const pressure=(id,year,type)=>byUnit.get(id)?.periods?.[String(year)]?.[type]??null;
    const pressureValue=(item,key)=>item&&Number.isFinite(Number(item[key]))?Number(item[key]):null;
    function renderTable(aId,bId){
      const a=latestFor(aId),b=latestFor(bId),sa=seriesFor(aId),sb=seriesFor(bId),fa=forecasts.get(aId),fb=forecasts.get(bId);
      const rows=[
        ['Área total',`${fmt(a.boundary_ha)} ha`,`${fmt(b.boundary_ha)} ha`],
        [`Vegetação observada · ${a.year}`,`${fmt(a.native_vegetation_ha)} ha · ${fmt(pct(a))}%`,`${fmt(b.native_vegetation_ha)} ha · ${fmt(pct(b))}%`],
        ['Mudança desde o primeiro ano',`${fmt(pct(sa.at(-1))-pct(sa[0]))} p.p. · ${fmt(sa.at(-1).native_vegetation_ha-sa[0].native_vegetation_ha)} ha`,`${fmt(pct(sb.at(-1))-pct(sb[0]))} p.p. · ${fmt(sb.at(-1).native_vegetation_ha-sb[0].native_vegetation_ha)} ha`],
        ['Estimativa experimental · 2026',fa?`${fmt(fa.ha)} ha · ${fmt(fa.pct)}%`:'Sem estimativa',fb?`${fmt(fb.ha)} ha · ${fmt(fb.pct)}%`:'Sem estimativa'],
        ['Queimadas · 2025 completo',...[aId,bId].map(id=>{const x=pressure(id,2025,'fire');return x?`${fmt(x.areaHa)} ha · ${fmt(x.percent)}%`:'Sem dado';})],
        ['Queimadas · jan–ago 2026',...[aId,bId].map(id=>{const x=pressure(id,2026,'fire');return x?`${fmt(x.areaHa)} ha · ${fmt(x.percent)}%`:'Sem dado';})],
        ['PRODES · 2026',...[aId,bId].map(id=>{const x=pressure(id,2026,'deforestation');return x?`${fmt(x.areaHa)} ha · ${fmt(x.percent)}%`:'Sem dado';})]
      ];
      appendTable(rows);
    }
    function render(){
      const aId=selectA.value,bId=selectB.value,a=latestFor(aId),b=latestFor(bId),sa=seriesFor(aId),sb=seriesFor(bId),type=chartType.value,unit=metricSelect.value;
      setText('compare-name-a',a.name);setText('compare-name-b',b.name);
      setText('compare-current-a',`${fmt(a.native_vegetation_ha)} ha`);setText('compare-current-b',`${fmt(b.native_vegetation_ha)} ha`);
      setText('compare-percent-a',`${fmt(pct(a))}% da área · ${a.year}`);setText('compare-percent-b',`${fmt(pct(b))}% da área · ${b.year}`);
      setText('compare-table-a',a.name);setText('compare-table-b',b.name);
      const metric=unit==='percent'?'percent':'areaHa';
      if(type==='history'){
        setText('compare-chart-title','Evolução da vegetação nativa');setText('compare-chart-help',unit==='percent'?'Percentual da área da UC, para comparar unidades de tamanhos diferentes.':'Hectares com vegetação nativa observados em cada UC.');
        setText('comparison-context','Fonte: MapBiomas. Cada linha mostra valores observados; a projeção não faz parte deste gráfico.');
        lineChart(years,[{color:colors[0],values:years.map(y=>{const x=sa.find(r=>Number(r.year)===y);return x?metricValue(x):null;})},{color:colors[1],values:years.map(y=>{const x=sb.find(r=>Number(r.year)===y);return x?metricValue(x):null;})}],'Série histórica observada da vegetação nativa');
      }else if(type==='change'){
        setText('compare-chart-title','Mudança acumulada na série observada');setText('compare-chart-help','Compara o primeiro e o último ano disponível para cada UC.');
        setText('comparison-context','A mudança em percentual é expressa em pontos percentuais (p.p.); valores positivos indicam aumento da cobertura observada.');
        const vA=unit==='percent'?pct(sa.at(-1))-pct(sa[0]):Number(sa.at(-1).native_vegetation_ha)-Number(sa[0].native_vegetation_ha);
        const vB=unit==='percent'?pct(sb.at(-1))-pct(sb[0]):Number(sb.at(-1).native_vegetation_ha)-Number(sb[0].native_vegetation_ha);
        barChart([`${sa[0].year}–${sa.at(-1).year}`],[{label:'Área A',color:colors[0],values:[vA]},{label:'Área B',color:colors[1],values:[vB]}],'Mudança da vegetação nativa desde o primeiro ano observado',true);
      }else if(type==='forecast'){
        setText('compare-chart-title','Cobertura observada e estimativa para 2026');setText('compare-chart-help','O trecho estimado é experimental e está separado das observações.');
        setText('comparison-context','Fonte observada: MapBiomas. 2026: estimativa experimental do Random Forest; não representa uma previsão espacial validada.');
        const obsA=unit==='percent'?pct(a):Number(a.native_vegetation_ha),obsB=unit==='percent'?pct(b):Number(b.native_vegetation_ha),foreA=forecasts.get(aId),foreB=forecasts.get(bId);
        const valA=unit==='percent'?foreA?.pct:foreA?.ha,valB=unit==='percent'?foreB?.pct:foreB?.ha;
        barChart([`${a.year} observado`,'2026 estimado'],[{label:'Área A',color:colors[0],values:[obsA,Number.isFinite(valA)?valA:null]},{label:'Área B',color:colors[1],values:[obsB,Number.isFinite(valB)?valB:null]}],'Vegetação observada e estimativa experimental para 2026');
      }else if(type==='fire'){
        setText('compare-chart-title','Área atingida por queimadas');setText('compare-chart-help','2025 é ano completo; 2026 contém somente janeiro a agosto.');
        setText('comparison-context','As barras comparam métricas por UC, mas os intervalos têm duração diferente: não interprete 2025 e 2026 como totais anuais equivalentes.');
        barChart(['2025 completo','2026 · jan–ago'],[{label:'Área A',color:colors[0],values:[pressureValue(pressure(aId,2025,'fire'),metric),pressureValue(pressure(aId,2026,'fire'),metric)]},{label:'Área B',color:colors[1],values:[pressureValue(pressure(bId,2025,'fire'),metric),pressureValue(pressure(bId,2026,'fire'),metric)]}],'Comparação de área atingida por queimadas');
      }else{
        setText('compare-chart-title','Desmatamento observado pelo PRODES, por ano');setText('compare-chart-help','Camadas anuais disponíveis de 2013 a 2026. Os períodos anteriores usam classes agrupadas e ficam fora desta série.');
        setText('comparison-context','Área sobreposta aos limites das UCs, conforme a base processada do projeto. O período PRODES, inclusive 2026, pode não corresponder a um ano civil completo; estes valores não são a taxa oficial do INPE.');
        lineChart(prodesYears,[{color:colors[0],values:prodesYears.map(y=>pressureValue(pressure(aId,y,'deforestation'),metric))},{color:colors[1],values:prodesYears.map(y=>pressureValue(pressure(bId,y,'deforestation'),metric))}],'Série PRODES de área de desmatamento por unidade de conservação');
      }
      renderTable(aId,bId);
    }
    selectA.addEventListener('change',render);selectB.addEventListener('change',render);chartType.addEventListener('change',render);metricSelect.addEventListener('change',render);render();
  }catch(error){
    console.error('Falha ao carregar comparação de UCs:',error);
    chart.textContent='Não foi possível carregar os dados de comparação.';
  }
}
