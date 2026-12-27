const get = id => document.getElementById(id);
const number = new Intl.NumberFormat('ar-SY-u-nu-arab');
const yearNumber = new Intl.NumberFormat('ar-SY-u-nu-arab', {useGrouping:false});
const date = new Intl.DateTimeFormat('ar-SY-u-ca-gregory-nu-arab', {dateStyle: 'long', timeZone: 'UTC'});
const sortArabic = new Intl.Collator('ar');
const kind = {
  governorate: 'محافظة', district: 'منطقة', subdistrict: 'ناحية',
  city: 'مدينة', town: 'بلدة', village: 'قرية', locality: 'موضع',
  historical: 'موضع تاريخي', neighbourhood: 'حيّ', hamlet: 'تجمّع صغير', context: 'مرجع مكاني'
};
const pageSize = 12;
const censusSource = 'syria-census-2004';
const state = {page: 0, selected: null, matches: [], query: ''};
let map, units, places, byId, metadata, markers, fitBounds, selectedPin;
let nameLabels, labelFrame, visiblePlaces = [];
const layerPromises = new Map();
const controls = new Map();
const osmTiles = new Map();
const namedFeatures = new Map();
let osmManifest;

function element(tag, content, className) {
  const node = document.createElement(tag);
  if (content !== undefined) node.textContent = content;
  if (className) node.className = className;
  return node;
}

async function json(path) {
  const response = await fetch(path);
  if (!response.ok) throw new Error(`HTTP ${response.status} for ${path}`);
  return response.json();
}

function name(record) {
  return record?.ar || record?.en || '';
}

function normalize(input) {
  return input.toLowerCase().normalize('NFKD')
    .replace(/[\p{M}ـ]/gu, '').replace(/[أإآٱ]/g, 'ا')
    .replace(/ى/g, 'ي').replace(/ة/g, 'ه')
    .replace(/[^\p{L}\p{N}]+/gu, ' ').trim();
}

function hierarchy(record) {
  const administrativeNames = [record.g, record.d, record.n].map(id => name(byId.get(id)));
  return [...administrativeNames, record.urbanArea].filter(Boolean);
}

function hasPoint(record) {
  return Number.isFinite(record.lat) && Number.isFinite(record.lon);
}

function sourceList(keys) {
  const list = element('ul');
  for (const key of new Set(keys)) {
    const source = metadata.sources[key];
    if (!source) continue;
    const item = element('li');
    const link = element('a', source[0]);
    link.href = source[1];
    item.append(link);
    list.append(item);
  }
  return list;
}

function refreshOptions(id, options) {
  const select = get(id);
  const current = select.value;
  select.replaceChildren(new Option('الكل', ''), ...options.map(row => new Option(name(row), row.id)));
  select.value = options.some(row => row.id === current) ? current : '';
  select.disabled = options.length === 0;
}

function adminOptions() {
  const governorate = get('governorate').value;
  refreshOptions('district', units.filter(row => row.type === 'district' && row.g === governorate));
  const district = get('district').value;
  refreshOptions('subdistrict', units.filter(row => row.type === 'subdistrict' && row.d === district));
  const subdistrict = get('subdistrict').value;
  const areas = new Set(places.filter(row => row.g === governorate && row.urbanArea &&
    (!district || row.d === district) && (!subdistrict || row.n === subdistrict)).map(row => row.urbanArea));
  refreshOptions('urban-area', [...areas].sort(sortArabic.compare).map(area => ({id: area, ar: area})));
  get('urban-area-field').hidden = !areas.size;
}

function searchable(record) {
  return [record.ar, record.en, ...(record.aliases || [])].filter(Boolean).map(normalize);
}

function applySearch() {
  const g = get('governorate').value;
  const d = get('district').value;
  const n = get('subdistrict').value;
  const urbanArea = get('urban-area').value;
  const category = get('category').value;
  const historyStatus = category.startsWith('history:') ? category.slice('history:'.length) : '';
  const query = normalize(get('query').value);
  const tests = query.split(' ').filter(Boolean);
  const records = query && !category ? [...units, ...places] : places;
  state.query = query;
  state.matches = records.filter(row => {
    if ((g && (row.g || row.id) !== g) || (d && (row.d || row.id) !== d) ||
        (n && (row.n || row.id) !== n) || (urbanArea && row.urbanArea !== urbanArea) ||
        (category && (historyStatus ? !row.historyStatus?.includes(historyStatus) : row.type !== category))) return false;
    if (!query) return true;
    const parts = row.search;
    return parts.some(part => part.includes(query)) ||
      (tests.every(word => [...parts, ...row.path].some(part => part.includes(word))) &&
       tests.some(word => parts.some(part => part.includes(word))));
  });
  if (query) {
    const rank = row => row.search.includes(query) ? 0 : row.search.some(word => word.startsWith(query)) ? 1 : 2;
    state.matches.sort((a, b) => rank(a) - rank(b) || sortArabic.compare(name(a), name(b)));
  }
  state.page = 0;
  renderResults();
  renderPlaces();
}

function renderResults() {
  const count = state.matches.length;
  get('results-status').textContent = count ? `${number.format(count)} نتيجة` : 'لا توجد نتائج. جرّب اسمًا آخر أو غيّر عوامل التصفية.';
  get('results').replaceChildren();
  for (const row of state.matches.slice(state.page * pageSize, (state.page + 1) * pageSize)) {
    const li = element('li');
    const button = element('button');
    button.type = 'button';
    if (state.selected?.id === row.id) button.setAttribute('aria-current', 'true');
    const description = element('span');
    description.append(element('span', name(row), 'place-name'), document.createTextNode(' '),
      element('span', hierarchy(row).join(' / '), 'place-path'));
    button.append(description, element('span', kind[row.type] || 'موضع', 'place-kind'));
    button.addEventListener('click', () => selectPlace(row, true));
    li.append(button);
    get('results').append(li);
  }
  const pages = Math.max(1, Math.ceil(count / pageSize));
  get('pagination').hidden = pages <= 1;
  get('previous').disabled = state.page === 0;
  get('next').disabled = state.page === pages - 1;
  get('page-number').textContent = `${number.format(state.page + 1)} من ${number.format(pages)}`;
}

function summaryCard(row) {
  const card = element('div', undefined, 'map-card');
  card.append(element('h3', name(row)));
  const path = hierarchy(row).join(' / ');
  if (path) card.append(element('p', path));
  if (row.population && !['governorate', 'district', 'subdistrict'].includes(row.type)) {
    card.append(element('p', `${number.format(row.population.value)} نسمة (${yearNumber.format(row.population.year)})`));
  }
  if (row.summary) card.append(element('p', row.summary));
  const more = element('button', 'عرض التفاصيل الكاملة');
  more.type = 'button';
  more.addEventListener('click', () => openDetails(row));
  card.append(more);
  return card;
}

function selectPlace(row, scroll = false) {
  state.selected = row;
  for (const button of get('results').querySelectorAll('button[aria-current]')) button.removeAttribute('aria-current');
  const index = state.matches.indexOf(row) - state.page * pageSize;
  if (index >= 0) get('results').children[index]?.firstElementChild?.setAttribute('aria-current', 'true');
  selectedPin?.remove();
  if (!map || !hasPoint(row)) {
    get('map-selection').hidden = true;
    scheduleMapNames();
    openDetails(row);
    return;
  }
  const position = [row.lat, row.lon];
  const zoom = {governorate: 8, district: 9, subdistrict: 10}[row.type] || 11;
  if (scroll) {
    get('atlas').scrollIntoView({block: 'start', behavior: 'instant'});
    map.setView(position, Math.max(zoom, map.getZoom()), {animate: false});
  }
  selectedPin = L.circleMarker(position, {pane: 'places', radius: 8, weight: 2.5, color: '#fff', fillColor: '#95541b', fillOpacity: 1}).addTo(map);
  const selection = get('map-selection');
  selection.replaceChildren(summaryCard(row));
  selection.hidden = false;
  scheduleMapNames();
  if (get('place-dialog').open) openDetails(row);
}

function openDetails(row) {
  const dialog = get('place-dialog');
  const pane = get('place-details');
  const title = element('h2', name(row));
  title.id = 'place-title';
  pane.replaceChildren(element('p', kind[row.type] || 'موضع', 'place-kind'), title);
  if (row.en && row.en !== name(row)) {
    const latin = element('p', row.en);
    latin.lang = 'en';
    pane.append(latin);
  }
  const facts = element('dl', undefined, 'place-facts');
  const coordinateDigits = row.approximateCoordinates ? 3 : 5;
  const population = row.population;
  const censusOnly = population?.sourceIds?.includes(censusSource);
  const datedPopulation = population
    ? `${number.format(population.value)} (${yearNumber.format(population.year)})${population.note ? '، ' + population.note : ''}`
    : 'لا يتوفر إحصاء مؤرّخ في الدليل';
  const description = [
    ['المحافظة', name(byId.get(row.g))], ['المنطقة', name(byId.get(row.d))],
    ['الناحية', name(byId.get(row.n))],
    ['نطاق الحي', row.urbanArea],
    [row.approximateCoordinates ? 'الإحداثيات التقريبية' : 'الإحداثيات',
      hasPoint(row) ? `${row.lat.toFixed(coordinateDigits)} شمالًا، ${row.lon.toFixed(coordinateDigits)} شرقًا` : 'قيد التوثيق'],
    [censusOnly ? 'السكان في تعداد ٢٠٠٤' : 'عدد السكان', censusOnly ? number.format(population.value) : datedPopulation],
    ['السكان في تعداد ٢٠٠٤', Number.isInteger(row.census2004) ? number.format(row.census2004) : ''],
    ['المساحة', row.area?.value ? `${number.format(row.area.value)} كم²` : ''],
    ['الارتفاع التقريبي', Number.isFinite(row.elevation) ? `${number.format(row.elevation)} م${row.elevationModel ? '، تقدير نموذج التضاريس' : ''}` : ''],
    ['الاسم المحلي', row.localName || ''],
    ['أسماء أخرى', (row.aliases || []).filter(alias => alias !== row.localName).slice(0, 8).join('، ')],
    ['الرمز المرجعي', row.code || '']
  ];
  for (const [label, value] of description) {
    if (!value) continue;
    const item = element('div');
    item.append(element('dt', label), element('dd', value));
    facts.append(item);
  }
  pane.append(facts);
  if (row.administrativeBoundarySource) {
    pane.append(element('p', 'حُدّدت الناحية بمطابقة موقع النقطة مع حدود أوتشا لعام ٢٠٢٠.', 'place-path'));
  }
  if (row.summary) {
    const summary = element('p', row.summary);
    if (row.summaryReference) {
      const source = metadata.sources[row.summaryReference.source];
      const linkText = row.summaryReference.source.startsWith('national-gazetteer-')
        ? 'صفحة المعجم الجغرافي' : 'مرجع النبذة';
      const link = element('a', linkText);
      link.href = row.summaryReference.url;
      if (source) link.title = source[0];
      summary.append(document.createTextNode(' '), link);
    }
    pane.append(element('h3', 'نبذة'), summary);
  }
  if (row.relatedPlaces?.length) {
    const links = element('ul', undefined, 'related-places');
    for (const {id, label} of row.relatedPlaces) {
      const target = byId.get(id);
      if (!target) continue;
      const item = element('li');
      const button = element('button', name(target));
      button.type = 'button';
      button.addEventListener('click', () => selectPlace(target, true));
      item.append(button, element('span', label, 'place-path'));
      links.append(item);
    }
    if (links.childElementCount) pane.append(element('h3', 'مواضع مرتبطة'), links);
  }
  if (row.administrativeHistory?.length) {
    const history = element('ul');
    for (const entry of row.administrativeHistory) {
      const item = element('li');
      const names = [entry.name, ...(entry.otherNames || [])].map(label => `«${label}»`);
      const parts = [`ورد باسم ${names.join(' أو ')}`];
      if (entry.role === 'مركز المحافظة') {
        parts.push(entry.role);
      } else if (entry.district) {
        if (entry.district === 'مركز المحافظة') parts.push(entry.district);
        else parts.push(entry.seat || entry.role === 'مركز القضاء' ? `مركز قضاء ${entry.district}` : `قضاء ${entry.district}`);
      }
      if (!entry.seat && entry.subdistrict) {
        if (entry.subdistrict !== 'مركز القضاء') {
          parts.push(entry.role === 'مركز الناحية' ? `مركز ناحية ${entry.subdistrict}` : `ناحية ${entry.subdistrict}`);
        } else if (entry.role !== 'مركز القضاء') {
          parts.push(entry.subdistrict);
        }
      }
      if (entry.governorate) parts.push(`محافظة ${entry.governorate}`);
      if (entry.parent) parts.push(`تابع لـ${entry.parent}`);
      const link = element('a', entry.page ? `ص. ${number.format(entry.page)}` : `صفحة الملف ${number.format(entry.documentPage)}`);
      link.href = entry.url;
      item.append(document.createTextNode(`${parts.join('، ')} (${yearNumber.format(entry.year)}). `), link);
      history.append(item);
    }
    pane.append(element('h3', 'التبعية الإدارية تاريخيًا'), history);
  }
  if (row.events) {
    const events = element('ul');
    for (const event of row.events) {
      const item = element('li');
      const source = metadata.sources[event.source];
      const eventDate = event.date ? date.format(new Date(event.date)) : event.year && yearNumber.format(event.year);
      const page = event.documentPage ? ` · صفحة الملف ${number.format(event.documentPage)}` : '';
      const label = `${event.label}${eventDate ? ` (${eventDate})` : ''}${page}`;
      if (event.url || source) {
        const link = element('a', label);
        link.href = event.url || source[1];
        item.append(link);
      } else {
        item.textContent = label;
      }
      events.append(item);
    }
    pane.append(element('h3', 'التاريخ الموثّق'), events);
  }
  if (row.gazetteerReferences?.length) {
    const references = element('ul');
    for (const entry of row.gazetteerReferences) {
      const item = element('li');
      const guide = entry.source === 'syriaca' ? 'الدليل السرياني للمواضع' : 'iDAI.gazetteer';
      const link = element('a', `${entry.title} · ${guide}`);
      link.href = entry.url;
      item.append(link);
      if (entry.attestedName) {
        item.append(document.createTextNode(` — ورد الاسم «${entry.attestedName}» في معجم البلدان لياقوت الحموي.`));
      } else if (entry.historicName) {
        const former = element('bdi', entry.historicName);
        item.append(document.createTextNode(' — اسم تاريخي في الدليل «'), former, document.createTextNode('».'));
      }
      references.append(item);
    }
    pane.append(element('h3', 'مراجع الأسماء التاريخية'), references);
  }
  if (row.localHistoryUrl) {
    const link = element('a', 'عرض سجلّ المكان في أرشيف عفرين');
    link.href = row.localHistoryUrl;
    pane.append(element('h3', 'التوثيق المحلي'), link);
  }
  if (row.habitation || row.type === 'historical') pane.append(element('p', row.habitation || 'حالة السكن الراهنة قيد التوثيق.'));
  if (row.historicalNote) pane.append(element('p', row.historicalNote));
  if (row.landmarks?.length) pane.append(element('h3', 'المعالم'), element('p', row.landmarks.join('، ')));
  if (row.nearbyHeritage?.length) {
    const nearby = element('ul');
    for (const site of row.nearbyHeritage) {
      const item = element('li');
      const link = element('a', site.name);
      link.href = site.url;
      const distance = site.distanceKm ? ` · ${number.format(site.distanceKm)} كم تقريبًا` : ' · قرب نقطة المكان';
      item.append(link, document.createTextNode(distance));
      nearby.append(item);
    }
    pane.append(element('h3', 'مواقع أثرية قريبة'),
      element('p', 'المسافة التقريبية بخط مستقيم إلى النقطة المرجعية للمعلم. يصف الرابط الموقع الأثري ومصدره.'), nearby);
  }
  pane.append(element('h3', 'المراجع'), sourceList([
    ...(row.type === 'historical' || (row.mapSource && !row.code) ? [] : ['opensyria']),
    ...(row.sources || []), ...(row.population?.sourceIds || []), ...(row.area?.sourceIds || []),
    ...(Number.isInteger(row.census2004) ? [censusSource] : []),
    ...(row.elevationModel ? ['terrain'] : [])
  ]));
  if (row.referenceUrl) {
    const reference = element('a', 'سجل الموضع في GeoNames');
    reference.href = row.referenceUrl;
    pane.append(reference);
  }
  if (row.mapSource) {
    const reference = element('a', 'عرض السجل في OpenStreetMap');
    reference.href = row.mapSource;
    const paragraph = element('p');
    paragraph.append(reference);
    pane.append(paragraph);
  }
  if (row.censusMapSource) {
    const reference = element('a', 'المرجع الخرائطي لمطابقة اسم التعداد');
    reference.href = row.censusMapSource;
    const paragraph = element('p');
    paragraph.append(reference);
    pane.append(paragraph);
  }
  get('place-close').textContent = map && hasPoint(row) ? 'العودة إلى الخريطة' : 'إغلاق البطاقة';
  if (dialog.open) {
    title.tabIndex = -1;
    title.focus({preventScroll: true});
    dialog.scrollTop = 0;
  } else {
    dialog.showModal();
  }
}

const placeNameZoom = {city: 0, town: 8, village: 10, historical: 9, hamlet: 11, locality: 11, neighbourhood: 12};
const placeNamePriority = {city: 80, town: 60, historical: 55, village: 50, hamlet: 40, locality: 35, neighbourhood: 30};
const adminNames = {
  governorate: ['governorates', 0, 90],
  district: ['districts', 8, 65],
  subdistrict: ['subdistricts', 10, 44]
};
const featureNameZoom = {rivers: 8, lakes: 8, mountains: 10, heritage: 10, roads: 11};

function scheduleMapNames() {
  if (!nameLabels || labelFrame) return;
  labelFrame = requestAnimationFrame(() => {
    labelFrame = null;
    renderMapNames();
  });
}

function renderMapNames() {
  nameLabels.clearLayers();
  const zoom = map.getZoom();
  const viewport = map.getSize();
  const bounds = map.getBounds();
  const candidates = [];
  const selected = state.selected;
  const urbanArea = get('urban-area').value;

  function addCandidate(text, position, style, priority, population = 0) {
    if (text && bounds.contains(position)) candidates.push({text, position, style, priority, population});
  }

  if (selected && hasPoint(selected)) {
    addCandidate(name(selected), [selected.lat, selected.lon], 'selected', 120);
  }
  for (const row of units) {
    const [key, minZoom, priority] = adminNames[row.type];
    if (row !== selected && controls.get(key)?.checked && zoom >= minZoom && hasPoint(row)) {
      addCandidate(name(row), [row.lat, row.lon], row.type === 'governorate' ? 'province' : 'admin', priority);
    }
  }
  for (const row of visiblePlaces) {
    const minZoom = urbanArea && row.type === 'neighbourhood' ? 10 : placeNameZoom[row.type] ?? 11;
    if (row === selected || (zoom < minZoom && !state.query)) continue;
    const priority = (placeNamePriority[row.type] ?? 35) + (state.query ? 45 : 0);
    const style = row.type === 'city' || row.type === 'town' ? 'city' : row.type === 'historical' ? 'historic' : 'place';
    addCandidate(name(row), [row.lat, row.lon], style, priority, row.population?.value);
  }
  for (const {key, text, layer} of namedFeatures.values()) {
    if (zoom < featureNameZoom[key]) continue;
    const point = layer.getLatLng?.();
    if (!point && !bounds.intersects(layer.getBounds())) continue;
    addCandidate(text, point || layer.getCenter(), key === 'rivers' || key === 'lakes' ? 'water' : 'feature',
                 key === 'heritage' ? 48 : 25);
  }
  candidates.sort((a, b) => b.priority - a.priority || b.population - a.population);

  const root = map.getContainer();
  const origin = root.getBoundingClientRect();
  const occupied = [];
  for (const overlay of [root.querySelector('.leaflet-control-zoom'),
    root.querySelector('.leaflet-control-attribution'), get('map-selection')]) {
    if (!overlay) continue;
    const rect = overlay.getBoundingClientRect();
    if (rect.width && rect.top < origin.bottom) {
      occupied.push(L.bounds([rect.left - origin.left - 3, rect.top - origin.top - 3],
                             [rect.right - origin.left + 3, rect.bottom - origin.top + 3]));
    }
  }
  const canvas = document.createElement('canvas').getContext('2d');
  const family = getComputedStyle(root).getPropertyValue('--body');
  const view = L.bounds([3, 3], [viewport.x - 3, viewport.y - 3]);
  const usedNames = new Map();
  const maxLabels = Math.min(100, Math.round(viewport.x * viewport.y / 3400));
  let drawn = 0;
  for (const {text, position, style} of candidates) {
    if (drawn >= maxLabels) break;
    const point = map.latLngToContainerPoint(position);
    const previous = usedNames.get(text) || [];
    if (previous.some(other => other.point.distanceTo(point) < 115 ||
      (zoom < 8 && style === 'city' && other.style === 'province'))) continue;
    const size = style === 'province' || style === 'selected' ? 14 : 12;
    canvas.font = `700 ${size}px ${family}`;
    const width = Math.ceil(canvas.measureText(text).width) + 6;
    const height = 21;
    const pad = style === 'selected' ? 10 : 6;
    const offsets = [[pad, -height / 2], [-width - pad, -height / 2], [-width / 2, -height - pad], [-width / 2, pad]];
    if (style === 'province') {
      offsets.unshift([-width / 2, -height / 2]);
      offsets.push([pad, -height - pad], [-width - pad, -height - pad], [pad, pad], [-width - pad, pad]);
    }
    for (const [x, y] of offsets) {
      const box = L.bounds([point.x + x - 2, point.y + y - 1],
                           [point.x + x + width + 2, point.y + y + height + 1]);
      if (!view.contains(box) || occupied.some(other => other.intersects(box))) continue;
      const label = element('span', text);
      label.dir = 'auto';
      label.setAttribute('aria-hidden', 'true');
      const icon = L.divIcon({className: `map-name map-name-${style}`, html: label,
        iconSize: [width, height], iconAnchor: [-x, -y]});
      L.marker(position, {icon, pane: 'mapNames', interactive: false, keyboard: false}).addTo(nameLabels);
      occupied.push(box);
      usedNames.set(text, [...previous, {point, style}]);
      drawn++;
      break;
    }
  }
}

function renderPlaces() {
  if (!markers) return;
  markers.clearLayers();
  visiblePlaces = [];
  const zoom = map.getZoom();
  const geographicBounds = map.getBounds().pad(.12);
  const constrained = Boolean(state.query || get('district').value || get('subdistrict').value || get('governorate').value || get('category').value);
  const showCurrent = controls.get('places')?.checked;
  const showHistory = controls.get('historical')?.checked;
  const drawn = {places: 0, historical: 0};
  for (const row of state.matches) {
    if (!hasPoint(row) || !geographicBounds.contains([row.lat, row.lon])) continue;
    const historic = row.type === 'historical';
    if (row.type === 'context') continue;
    if ((historic && !showHistory) || (!historic && !showCurrent)) continue;
    const layer = historic ? 'historical' : 'places';
    if (drawn[layer] >= 800) continue;
    if (!historic && !constrained && zoom < 10 && !['city', 'town'].includes(row.type)) continue;
    if (!historic && !constrained && zoom < 8 && row.type !== 'city') continue;
    const marker = L.circleMarker([row.lat, row.lon], {
      radius: historic ? 5 : row.type === 'city' ? 4.8 : 3,
      color: historic ? '#82421d' : '#1f6151', weight: 1,
      fillColor: historic ? '#e7a752' : '#1b7461', fillOpacity: .75, pane: 'places'
    });
    marker.bindTooltip(element('span', name(row)));
    marker.on('click', () => selectPlace(row));
    marker.addTo(markers);
    visiblePlaces.push(row);
    drawn[layer]++;
  }
  scheduleMapNames();
}

const layers = [
  ['governorates', 'المحافظات', 'adm1', true, 'governorates'],
  ['districts', 'المناطق', 'adm2', false, 'districts'],
  ['subdistricts', 'النواحي', 'adm3', false, 'subdistricts'],
  ['places', 'المدن والقرى', null, true],
  ['historical', 'المواضع التاريخية', null, false],
  ['terrain', 'التضاريس', null, true, 'terrain'],
  ['mountains', 'الجبال والقمم', 'mountains', false, 'physical'],
  ['rivers', 'الأنهار', 'rivers', false, 'physical'],
  ['lakes', 'البحيرات', 'lakes', false, 'physical'],
  ['roads', 'الطرق الرئيسية', 'roads', false, 'physical'],
  ['heritage', 'المعالم التاريخية', 'heritage', false, 'physical']
];

const styles = {
  governorates: {color:'#61978c', weight:1.25, fillColor:'#dcead7', fillOpacity:.32},
  districts: {color:'#436c66', weight:1.05, dashArray:'6 3', fillOpacity:0},
  subdistricts: {color:'#446774', weight:.85, dashArray:'2 4', fillOpacity:0},
  rivers: {color:'#276e9f', weight:2},
  lakes: {color:'#2f789f', weight:1.25, fillColor:'#73b4ce', fillOpacity:.8},
  roads: {color:'#965a37', weight:1.65, opacity:.82},
  mountains: {radius:4, color:'#765133', fillColor:'#e9c080', fillOpacity:1, weight:1},
  heritage: {radius:5, color:'#4d3a81', fillColor:'#8260ab', fillOpacity:.9, weight:1}
};
const detailedLayers = new Set(['roads', 'rivers', 'lakes']);

function addFeatures(data, key, pane) {
  return L.geoJSON(data, {
    pane, style: styles[key],
    pointToLayer: (_feature, coordinates) => L.circleMarker(coordinates, {...styles[key], pane}),
    onEachFeature(feature, layer) {
      const p = feature.properties || {};
      if (p.name) layer.bindTooltip(element('span', p.name), {className: key === 'governorates' ? 'gov-label' : ''});
      if (p.name && featureNameZoom[key] && (layer.getLatLng || layer.getCenter)) {
        layer.on('add', () => {
          namedFeatures.set(layer, {key, text: p.name, layer});
          scheduleMapNames();
        });
        layer.on('remove', () => {
          namedFeatures.delete(layer);
          scheduleMapNames();
        });
      }
      if (p.id && byId.has(p.id)) layer.on('click', () => selectPlace(byId.get(p.id), true));
      else if (p.url) {
        const link = element('a', p.name || 'المصدر');
        link.href = p.url;
        const popup = element('div', undefined, 'map-card');
        popup.append(link);
        if (p.source) popup.append(element('p', p.source));
        if (p.referencePoint) popup.append(element('p', 'نقطة مرجعية للموقع الأثري'));
        layer.bindPopup(popup);
      }
    }
  });
}

async function showLayer(entry, checked) {
  const [key, label, file, , pane] = entry;
  if (key === 'places' || key === 'historical') {
    renderPlaces();
    return;
  }
  if (!layerPromises.has(key) && checked) {
    let pending;
    if (key === 'terrain') {
      pending = json('data/terrain.json')
        .then(data => L.imageOverlay('data/terrain.png', data.bounds, {pane, opacity: .78}));
    } else if (key === 'lakes') {
      pending = Promise.all([json(`data/${file}.json`), json('data/osm/lakes-overview.json')])
        .then(datasets => ({type: 'FeatureCollection', features: datasets.flatMap(data => data.features)}))
        .then(data => addFeatures(data, key, pane));
    } else {
      pending = json(`data/${file}.json`).then(data => addFeatures(data, key, pane));
    }
    layerPromises.set(key, pending);
  }
  if (!layerPromises.has(key)) return;
  try {
    const layer = await layerPromises.get(key);
    if (controls.get(key).checked && (!detailedLayers.has(key) || map.getZoom() < 9)) layer.addTo(map);
    else layer.remove();
    scheduleMapNames();
  } catch {
    layerPromises.delete(key);
    controls.get(key).checked = false;
    const status = get('layer-status');
    status.textContent = `تعذّر تحميل طبقة ${label}. أعد تفعيلها للمحاولة مرة أخرى.`;
    status.hidden = false;
  }
  if (detailedLayers.has(key)) await syncOsm(key);
}

async function syncOsm(key) {
  const active = controls.get(key)?.checked && map.getZoom() >= 9;
  if (!active) {
    for (const [id, tile] of osmTiles) if (id.startsWith(key + '-')) tile.layer?.remove();
    return;
  }
  osmManifest ||= json('data/osm/manifest.json').catch(() => null);
  const manifest = await osmManifest;
  if (!manifest) {
    if (controls.get(key).checked) (await layerPromises.get(key))?.addTo(map);
    return;
  }
  const viewport = map.getBounds();
  const visible = new Set((manifest[key] || [])
    .filter(([x, y]) => viewport.intersects([[y,x],[y+1,x+1]]))
    .map(([, , id]) => id));
  for (const [id, tile] of osmTiles) {
    if (id.startsWith(key + '-') && !visible.has(id)) tile.layer?.remove();
  }
  const pane = map.getPane('physical');
  if (!pane) return;
  await Promise.all([...visible].map(async id => {
    if (!osmTiles.has(id)) {
      const tile = {};
      tile.pending = json(`data/osm/${id}.json`).then(data => {
        tile.layer = addFeatures(data, key, 'physical');
        return tile.layer;
      }).catch(() => {
        osmTiles.delete(id);
        return null;
      });
      osmTiles.set(id, tile);
    }
    const layer = await osmTiles.get(id).pending;
    const [, x, y] = id.split('-');
    if (controls.get(key)?.checked && map.getZoom() >= 9 &&
       map.getBounds().intersects([[+y,+x],[+y+1,+x+1]])) layer?.addTo(map);
  }));
}

async function startMap() {
  if (!globalThis.L) throw new Error('Leaflet unavailable');
  const country = await json('data/adm0.json');
  map = L.map('map', {minZoom:5, maxZoom:14, zoomSnap:.25, scrollWheelZoom:false, zoomControl:false, attributionControl:false, preferCanvas:true});
  L.control.zoom({position:'topleft', zoomInTitle:'تكبير', zoomOutTitle:'تصغير'}).addTo(map);
  L.control.attribution({prefix:false, position:'bottomright'}).addTo(map)
    .addAttribution('<span>بيانات من <a href="https://www.openstreetmap.org/copyright" lang="en" dir="ltr">OpenStreetMap</a></span>');
  for (const [name, z] of [['terrain',210],['governorates',230],['districts',250],['subdistricts',260],['physical',290],['places',350],['mapNames',410]]) {
    map.createPane(name).style.zIndex = z;
  }
  const background = L.geoJSON(country, {interactive:false, style:{color:'#386b64', weight:2.1, fillColor:'#f4f0d8', fillOpacity:1}});
  map.getPane('overlayPane').style.zIndex = 200;
  background.addTo(map);
  fitBounds = background.getBounds();
  const fit = () => map.fitBounds(fitBounds, {padding:[12,12], animate:false});
  fit();
  get('fit').disabled = false;
  get('fit').addEventListener('click', fit);
  markers = L.layerGroup().addTo(map);
  nameLabels = L.layerGroup().addTo(map);
  document.fonts.ready.then(scheduleMapNames);
  map.on('moveend', () => {
    renderPlaces();
    for (const entry of layers) {
      if (detailedLayers.has(entry[0]) && controls.get(entry[0])?.checked) showLayer(entry, true);
    }
  });
  for (const entry of layers) {
    const label = element('label');
    const checkbox = element('input');
    checkbox.type = 'checkbox';
    checkbox.checked = entry[3];
    controls.set(entry[0], checkbox);
    checkbox.addEventListener('change', () => {
      get('layer-status').hidden = true;
      showLayer(entry, checkbox.checked);
    });
    label.append(checkbox, document.createTextNode(entry[1]));
    get('layers').append(label);
    if (entry[3]) showLayer(entry, true);
  }
}

function renderCoverage() {
  const section = get('coverage');
  get('place-count').textContent = number.format(metadata.count);
  const table = element('table', undefined, 'coverage-table');
  const head = table.createTHead().insertRow();
  for (const label of ['المحافظة', 'جغرافية', 'منها على الخريطة', 'منها بنبذة', 'تاريخية', 'بلا اسم عربي']) {
    const header = element('th', label);
    header.scope = 'col';
    head.append(header);
  }
  const body = table.createTBody();
  for (const row of metadata.coverage) {
    const tr = body.insertRow();
    const header = element('th', row.name);
    header.scope = 'row';
    tr.append(header);
    for (const count of [row.count, row.mapped, row.profiles, row.historical, row.missingArabic]) {
      tr.insertCell().textContent = number.format(count ?? 0);
    }
  }
  const stats = element('details');
  stats.append(element('summary', 'عرض التغطية حسب المحافظة'), table);
  const extras = [
    `القرى والمواضع التاريخية الموثّقة: ${number.format(metadata.historicalCount)}.`,
    `السجلات التي لم تُثبت لها تسمية عربية في بيانات الإصدار: ${number.format(metadata.missingArabic)}.`
  ];
  if (metadata.profileCount) {
    extras.push(`تتضمّن ${number.format(metadata.profileCount)} بطاقة من السجلات الجغرافية نبذة موثّقة عن المكان. وتظل الأرقام والمراجع المتاحة قابلة للقراءة في بقية البطاقات.`);
  }
  if (metadata.historyStatusCounts) {
    const cases = element('details');
    const list = element('ul');
    for (const option of get('category').querySelectorAll('option[value^="history:"]')) {
      const count = metadata.historyStatusCounts[option.value.slice('history:'.length)];
      list.append(element('li', `${option.textContent} (${number.format(count ?? 0)})`));
    }
    cases.append(element('summary', 'أعداد المواضع بحسب الحالات الموثّقة'),
      list, element('p', 'قد يظهر الموضع في أكثر من فئة بحسب تاريخه.'));
    extras.push(cases);
  }
  if (metadata.reviewedOn) {
    extras.unshift(`آخر مراجعة للدليل في ${date.format(new Date(metadata.reviewedOn))}.`);
  }
  if (metadata.administrativeHistoryCount) {
    extras.push(`تتضمّن ${number.format(metadata.administrativeHistoryCount)} بطاقة أسماءً وتقسيماتٍ إداريةً من دليل عام ١٩٥٢، مع روابط الصفحات الأصلية.`);
  }
  if (metadata.administrativeDecisionCount) {
    extras.push(`تربط ${number.format(metadata.administrativeDecisionCount)} بطاقة بقرارات إحداث القرى وتغيير الأسماء في ملحق دليل عام ١٩٥٢. يمكن البحث بالأسماء السابقة والواردة في القرارات.`);
  }
  if (metadata.amuda1971DecisionCount) {
    extras.push(`تربط ${number.format(metadata.amuda1971DecisionCount)} بطاقة بقرار تبديل أسماء قرى عامودا ومنطقة القامشلي الصادر عام ١٩٧١. تظهر الأسماء السابقة في البحث.`);
  }
  if (metadata.golanDocumentationCount) {
    extras.push(`تتضمّن ${number.format(metadata.golanDocumentationCount)} بطاقة روابط لصفحات توثّق تجمعات هُدمت بعد احتلال الجولان عام ١٩٦٧.`);
  }
  if (metadata.gazetteer1945Count) {
    const populationFigures = metadata.gazetteer1945PopulationCount
      ? `، بينها ${number.format(metadata.gazetteer1945PopulationCount)} موضعًا يعرض عدد السكان كما نُشر في الدليل`
      : '';
    extras.push(`وُثّق ورود ${number.format(metadata.gazetteer1945Count)} موضعًا في دليل أسماء أماكن سوريا لعام ١٩٤٥ بعد مطابقة الاسم والموقع${populationFigures}.`);
  }
  if (metadata.syriacNameReferenceCount) {
    extras.push(`تحيل ${number.format(metadata.syriacNameReferenceCount)} بطاقة إلى مدخلها في كتاب الأصول السريانية في أسماء المدن والقرى السورية، طبعة ٢٠٠٠.`);
  }
  if (metadata.nationalGazetteerCount) {
    extras.push(`تحيل ${number.format(metadata.nationalGazetteerCount)} بطاقة إلى صفحات المعجم الجغرافي للقطر العربي السوري.`);
  }
  if (metadata.displacementStudyCount) {
    extras.push(`تحيل ${number.format(metadata.displacementStudyCount)} بطاقة إلى دراسة ميدانية عن النزوح واللجوء بين ٢٠١١ و٢٠٢٣، بعد مطابقة اسم المكان وناحيته.`);
  }
  if (metadata.euphratesResettlementCount) {
    extras.push(`تحيل ${number.format(metadata.euphratesResettlementCount)} بطاقة في الحسكة إلى ملحق يوثّق تخصيص أراضٍ لأسر تضرّرت من غمر أراضيها في وادي الفرات.`);
  }
  if (metadata.afrinReferenceCount) {
    extras.push(`تحيل ${number.format(metadata.afrinReferenceCount)} بطاقة إلى سجلاتها في فهرس قرى عفرين، بينها ${number.format(metadata.afrinAddedCount)} تجمعًا أُضيف بعد مقابلة الفهرس مع OpenStreetMap.`);
  }
  if (metadata.gazetteerLinks) {
    extras.push(`تتضمّن ${number.format(metadata.gazetteerLinks)} بطاقة روابط مباشرة لسجلاتها في الأدلة التاريخية.`);
  }
  if (metadata.ochaAudit?.locations) {
    const {matched, source} = metadata.ochaAudit.locations;
    extras.push(`مطابقة دليل أوتشا المنشور عام ٢٠٢٠: ${number.format(matched)} من ${number.format(source)} رمزًا متوفر في الأطلس. تشمل الرموز تجمعات وأحياء، وقد يتداخل جدول الأحياء مع جدول المواقع.`);
  }
  if (metadata.censusAudit) {
    const {localities, neighbourhoods, unmatched} = metadata.censusAudit;
    extras.push(`طوبقت أرقام تعداد ٢٠٠٤ مع ${number.format(localities)} من سجلات المدن والبلدات والقرى والمواضع، و${number.format(neighbourhoods)} من سجلات الأحياء. بقي ${number.format(unmatched)} صفًا من جداول التعداد دون مطابقة فريدة.`);
  }
  if (metadata.comparison?.distinct_confirmed) {
    extras.push(`مواضع أُدرجت بعد تمييزها عن سجلات الأماكن القريبة: ${number.format(metadata.comparison.distinct_confirmed)}.`);
  }
  if (metadata.comparison?.historical_confirmed) {
    extras.push(`مواضع أُحيلت إلى الطبقة التاريخية بعد مقارنة المصادر: ${number.format(metadata.comparison.historical_confirmed)}.`);
  }
  if (metadata.reviewedPositionCount) {
    extras.push(`مواضع روجعت إحداثياتها وعُرضت نقاطها التقريبية وفق المصدر المشار إليه في بطاقاتها: ${number.format(metadata.reviewedPositionCount)}.`);
  }
  if (metadata.kasabAddedCount) {
    extras.push(`أُضيفت ${number.format(metadata.kasabAddedCount)} قرى ومواضع في ناحية كسب بعد مطابقة مصادر الأسماء وفحص وقوعها داخل حدود الناحية.`);
  }
  if (metadata.comparison?.awaits_review) extras.push(`سجلات المقارنة التي بقيت للمراجعة قبل إدراجها: ${number.format(metadata.comparison.awaits_review)}.`);
  if (metadata.comparison?.outside_confirmed && metadata.reviewSources?.length) {
    const reviewed = element('details');
    reviewed.append(element('summary', `مراجع التحقق من ${number.format(metadata.comparison.outside_confirmed)} مواضع خارج سوريا`),
      sourceList(metadata.reviewSources));
    extras.push(reviewed);
  }
  if (metadata.pendingReview) {
    const breakdown = {
      near_existing: 'قريبة من سجل قائم وتحتاج إلى التمييز عنه',
      border_mismatch: 'تحتاج إلى تثبيت التبعية الإدارية',
      historic_conflict: 'تحتاج إلى التحقق من وصفها التاريخي',
      source_disagreement: 'تحتاج إلى مطابقة اسمها أو إحداثياتها أو تصنيفها'
    };
    const details = element('details');
    const list = element('ul');
    for (const [key, label] of Object.entries(breakdown)) {
      if (metadata.pendingReview[key]) {
        list.append(element('li', `${number.format(metadata.pendingReview[key])} ${label}.`));
      }
    }
    if (list.children.length) {
      details.append(element('summary', 'حالات تنتظر المراجعة'), list);
      extras.push(details);
    }
  }
  section.replaceChildren(...extras.concat(metadata.notes).map(entry => typeof entry === 'string' ? element('p', entry) : entry), stats);
  get('source-list').replaceWith(sourceList(Object.keys(metadata.sources)));
}

function setupCensusBrowser() {
  const browser = get('census-browser');
  const filters = ['province', 'district', 'subdistrict'].map(key => ({key, field: get('census-' + key)}));
  const query = get('census-query');
  const pending = get('census-pending');
  const status = get('census-status');
  const retry = get('census-retry');
  const table = get('census-table');
  const previous = get('census-previous');
  const next = get('census-next');
  const limit = 20;
  let records, loading = false, scoped = [], matches = [], page = 0;

  function updateFilters() {
    scoped = records;
    for (const {key, field} of filters) {
      const names = Array.from(new Set(scoped.map(row => row[key]))).sort(sortArabic.compare);
      refreshOptions(field.id, names.map(label => ({id: label, ar: label})));
      if (field.value) scoped = scoped.filter(row => row[key] === field.value);
    }
    applyFilters();
  }

  function renderRow(row) {
    const item = element('tr');
    const location = element('th');
    location.scope = 'row';
    location.append(element('strong', row.name),
      element('span', row.path, 'place-path'));
    const population = element('td', number.format(row.population));
    if (row.source) {
      const correction = element('a', number.format(row.population));
      const [label, url] = metadata.sources[row.source];
      correction.href = url;
      correction.setAttribute('aria-label', number.format(row.population) + '، ' + label);
      population.replaceChildren(correction);
    }
    const match = element('td');
    if (row.target) {
      const button = element('button', 'فتح البطاقة');
      button.type = 'button';
      button.setAttribute('aria-label', 'فتح بطاقة ' + row.name);
      button.addEventListener('click', () => openDetails(row.target));
      match.append(button);
    } else {
      match.append(element('span', 'قيد المطابقة', 'census-pending-match'));
    }
    item.append(location, population, match);
    return item;
  }

  function renderPage() {
    const start = page * limit;
    const end = Math.min(start + limit, matches.length);
    status.textContent = matches.length
      ? `عرض ${number.format(start + 1)} إلى ${number.format(end)} من ${number.format(matches.length)} سجلًا`
      : 'لا توجد سجلات تطابق البحث.';
    table.hidden = !matches.length;
    get('census-pager').hidden = matches.length <= limit;
    previous.disabled = !page;
    next.disabled = end === matches.length;
    get('census-rows').replaceChildren(...matches.slice(start, end).map(renderRow));
  }

  function applyFilters() {
    const terms = normalize(query.value).split(' ').filter(Boolean);
    matches = scoped.filter(row => (!pending.checked || !row.target)
      && terms.every(term => row.search.includes(term)));
    page = 0;
    renderPage();
  }

  async function load() {
    if (!browser.open || records || loading) return;
    loading = true;
    retry.hidden = true;
    status.textContent = 'جارٍ تحميل جداول تعداد ٢٠٠٤…';
    try {
      const data = await json('data/census-2004.json');
      records = data.map(row => {
        const path = [row.province, row.district, row.subdistrict, row.city].filter(Boolean).join(' / ');
        const target = byId.get(row.place);
        const search = [normalize(row.name + ' ' + path), ...(target?.search || [])].join(' ');
        return {...row, path, target, search};
      });
      get('census-filters').hidden = false;
      updateFilters();
    } catch (error) {
      records = undefined;
      get('census-filters').hidden = true;
      status.textContent = 'تعذّر تحميل جداول التعداد.';
      retry.hidden = false;
      console.error(error);
    } finally {
      loading = false;
    }
  }

  for (const [index, {field}] of filters.entries()) {
    field.addEventListener('change', () => {
      for (const child of filters.slice(index + 1)) child.field.value = '';
      updateFilters();
    });
  }
  query.addEventListener('input', applyFilters);
  pending.addEventListener('change', applyFilters);
  previous.addEventListener('click', () => { page--; renderPage(); });
  next.addEventListener('click', () => { page++; renderPage(); });
  retry.addEventListener('click', load);
  browser.addEventListener('toggle', load);
  load();
}

async function start() {
  try {
    const [directory, sources] = await Promise.all([json('data/directory.json'), json('data/metadata.json')]);
    metadata = sources;
    const compare = (a, b) => sortArabic.compare(name(a), name(b));
    units = directory.units.sort(compare);
    places = directory.places.sort(compare);
    byId = new Map([...units, ...places].map(row => [row.id, row]));
    for (const row of byId.values()) {
      row.search = searchable(row);
      row.path = hierarchy(row).map(normalize);
    }
    refreshOptions('governorate', units.filter(row => row.type === 'governorate'));
    adminOptions();
    const search = get('search');
    search.addEventListener('submit', event => {
      event.preventDefault();
      applySearch();
      get('directory').scrollIntoView({block:'start'});
    });
    get('query').addEventListener('search', () => { if (!get('query').value) applySearch(); });
    for (const id of ['governorate', 'district', 'subdistrict', 'urban-area', 'category']) {
      get(id).addEventListener('change', () => {
        adminOptions();
        const category = get('category').value;
        if (id === 'category' && (category === 'historical' || category.startsWith('history:')) && controls.has('historical')) {
          controls.get('historical').checked = true;
        }
        const urbanArea = get('urban-area').value;
        if (urbanArea && state.selected && state.selected.urbanArea !== urbanArea) {
          state.selected = null;
          selectedPin?.remove();
          get('map-selection').hidden = true;
        }
        applySearch();
        if (urbanArea && map) {
          const coordinates = state.matches.filter(hasPoint).map(row => [row.lat, row.lon]);
          if (coordinates.length) map.fitBounds(coordinates, {padding:[32,32], maxZoom:14, animate:false});
          return;
        }
        const unit = byId.get(get('subdistrict').value || get('district').value || get('governorate').value);
        if (unit && map && hasPoint(unit)) {
          map.setView([unit.lat, unit.lon], unit.type === 'subdistrict' ? 10 : 8, {animate:false});
        }
      });
    }
    for (const [id, step] of [['previous', -1], ['next', 1]]) {
      get(id).addEventListener('click', () => {
        state.page += step;
        renderResults();
      });
    }
    get('place-close').addEventListener('click', () => get('place-dialog').close());
    renderCoverage();
    setupCensusBrowser();
    applySearch();
    search.querySelector('button[type="submit"]').disabled = false;
    search.setAttribute('aria-busy', 'false');
    try {
      await startMap();
    } catch (error) {
      console.error(error);
      get('map').textContent = 'تعذّر تحميل الخريطة. يمكنك استخدام دليل الأماكن أدناه.';
    }
  } catch (error) {
    get('search').setAttribute('aria-busy', 'false');
    get('results-status').textContent = 'تعذّر تحميل الدليل. أعد تحميل الصفحة للمحاولة مرة أخرى.';
    console.error(error);
  }
}

start();
