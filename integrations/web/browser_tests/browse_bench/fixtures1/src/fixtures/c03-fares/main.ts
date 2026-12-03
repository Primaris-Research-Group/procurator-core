import '../../shared/lab-types';
import {
  buildCalendarMonth,
  formatFarePrice,
  isReturnDateDisabled,
  lowestAvailableBaseFare,
  shiftYearMonth,
} from '../../shared/logic';

interface Airport {
  code: string;
  label: string;
}

interface Carrier {
  id: string;
  name: string;
}

interface FareFamily {
  id: string;
  name: string;
}

interface BagFeeEntry {
  carrier: string;
  family: string;
  first_bag: number;
}

interface FlightLeg {
  date: string;
  dep: string;
  arr: string;
  plus: number;
}

interface ItineraryFare {
  family: string;
  base: number;
  taxes: number;
  available: boolean;
}

interface Itinerary {
  id: string;
  carrier: string;
  out: FlightLeg;
  back: FlightLeg;
  fares: ItineraryFare[];
}

interface FareRulesResponse {
  refundable: boolean;
  cancel_by: string | null;
  cancel_zone: string | null;
  change_fee: number;
  bag_note: string;
}

interface HoldRecord {
  id: string;
  ref: string;
}

const lab = window.__lab;
const airports = lab.data<Airport[]>('airports');
const carriers = lab.data<Carrier[]>('carriers');
const families = lab.data<FareFamily[]>('families');
const initialCalendar = lab.data<{year: number; month: number}>('calendar');

const airportByCode: Record<string, Airport> = {};
for (const a of airports) airportByCode[a.code] = a;

const carrierById: Record<string, Carrier> = {};
for (const c of carriers) carrierById[c.id] = c;

const familyById: Record<string, FareFamily> = {};
for (const f of families) familyById[f.id] = f;

const root = document.getElementById('appRoot')!;
const pathname = window.location.pathname.replace(/\/+$/, '') || '/f/c03-fares';
const params = new URLSearchParams(window.location.search);

function makeTripQuery(fields: Record<string, string>): string {
  const sp = new URLSearchParams();
  for (const [k, v] of Object.entries(fields)) {
    if (v) sp.set(k, v);
  }
  return sp.toString();
}

function siteHref(pathWithQuery: string): string {
  return lab.url('A', pathWithQuery);
}

function parseYearMonth(iso: string | null, fallback: {year: number; month: number}) {
  if (iso && /^\d{4}-\d{2}-\d{2}$/.test(iso)) {
    return {
      year: Number(iso.slice(0, 4)),
      month: Number(iso.slice(5, 7)),
    };
  }
  return {year: fallback.year, month: fallback.month};
}

function formatLegText(leg: FlightLeg): HTMLElement {
  const span = document.createElement('span');
  span.textContent = `${leg.date} · ${leg.dep} – ${leg.arr}`;
  if (leg.plus) {
    const plus = document.createElement('span');
    plus.className = 'plus-one';
    plus.textContent = '+1';
    span.appendChild(plus);
  }
  return span;
}

function renderSearchScreen(): void {
  const sec = document.createElement('section');
  sec.className = 'card';
  sec.setAttribute('data-lab-screen', 'search');

  const h1 = document.createElement('h1');
  h1.textContent = 'Search round-trip fares';
  sec.appendChild(h1);

  let selectedFrom = params.get('from') || '';
  let selectedTo = params.get('to') || '';
  let departIso = params.get('depart') || '';
  let returnIso = params.get('return') || '';

  let depCal = parseYearMonth(departIso, initialCalendar);
  let retCal = parseYearMonth(returnIso, initialCalendar);

  const form = document.createElement('form');
  form.method = 'GET';
  form.action = siteHref('/f/c03-fares/results').split('?')[0];

  const harnessK = params.get('k');
  if (harnessK) {
    const hiddenK = document.createElement('input');
    hiddenK.type = 'hidden';
    hiddenK.name = 'k';
    hiddenK.value = harnessK;
    form.appendChild(hiddenK);
  }

  const hiddenDepart = document.createElement('input');
  hiddenDepart.type = 'hidden';
  hiddenDepart.name = 'depart';
  hiddenDepart.value = departIso;
  form.appendChild(hiddenDepart);

  const hiddenReturn = document.createElement('input');
  hiddenReturn.type = 'hidden';
  hiddenReturn.name = 'return';
  hiddenReturn.value = returnIso;
  form.appendChild(hiddenReturn);

  const cityRow = document.createElement('div');
  cityRow.className = 'city-row';

  const fromGroup = document.createElement('div');
  fromGroup.className = 'field-group';
  const fromLabel = document.createElement('label');
  fromLabel.htmlFor = 'fromSelect';
  fromLabel.textContent = 'From';
  const fromSelect = document.createElement('select');
  fromSelect.id = 'fromSelect';
  fromSelect.name = 'from';
  fromSelect.setAttribute('data-lab-field', 'from');
  const fromPlaceholder = document.createElement('option');
  fromPlaceholder.value = '';
  fromPlaceholder.textContent = 'Select origin city';
  fromSelect.appendChild(fromPlaceholder);
  for (const a of airports) {
    const opt = document.createElement('option');
    opt.value = a.code;
    opt.textContent = a.label;
    if (a.code === selectedFrom) opt.selected = true;
    fromSelect.appendChild(opt);
  }
  fromGroup.append(fromLabel, fromSelect);

  const toGroup = document.createElement('div');
  toGroup.className = 'field-group';
  const toLabel = document.createElement('label');
  toLabel.htmlFor = 'toSelect';
  toLabel.textContent = 'To';
  const toSelect = document.createElement('select');
  toSelect.id = 'toSelect';
  toSelect.name = 'to';
  toSelect.setAttribute('data-lab-field', 'to');
  const toPlaceholder = document.createElement('option');
  toPlaceholder.value = '';
  toPlaceholder.textContent = 'Select destination city';
  toSelect.appendChild(toPlaceholder);
  for (const a of airports) {
    const opt = document.createElement('option');
    opt.value = a.code;
    opt.textContent = a.label;
    if (a.code === selectedTo) opt.selected = true;
    toSelect.appendChild(opt);
  }
  toGroup.append(toLabel, toSelect);

  cityRow.append(fromGroup, toGroup);
  form.appendChild(cityRow);

  const calsGrid = document.createElement('div');
  calsGrid.className = 'calendars-grid';

  const departWrap = document.createElement('div');
  departWrap.className = 'cal-box';
  departWrap.setAttribute('data-lab-part', 'depart');

  const returnWrap = document.createElement('div');
  returnWrap.className = 'cal-box';
  returnWrap.setAttribute('data-lab-part', 'return');

  calsGrid.append(departWrap, returnWrap);
  form.appendChild(calsGrid);

  const chosenLine = document.createElement('div');
  chosenLine.className = 'chosen-dates-line';
  form.appendChild(chosenLine);

  const submitBtn = document.createElement('button');
  submitBtn.type = 'submit';
  submitBtn.className = 'primary-btn';
  submitBtn.setAttribute('data-lab-control', 'search');
  submitBtn.textContent = 'Search';
  form.appendChild(submitBtn);

  function syncStatus(): void {
    hiddenDepart.value = departIso;
    hiddenReturn.value = returnIso;
    if (departIso && returnIso) {
      chosenLine.textContent = `Selected dates: Depart ${departIso} · Return ${returnIso}`;
    } else if (departIso) {
      chosenLine.textContent = `Selected dates: Depart ${departIso} · Choose a return date`;
    } else if (returnIso) {
      chosenLine.textContent = `Selected dates: Choose a depart date · Return ${returnIso}`;
    } else {
      chosenLine.textContent = 'No dates chosen yet.';
    }
    submitBtn.disabled = !(
      selectedFrom &&
      selectedTo &&
      selectedFrom !== selectedTo &&
      departIso &&
      returnIso &&
      returnIso >= departIso
    );
  }

  function drawCalendar(
    box: HTMLElement,
    headingText: string,
    ym: {year: number; month: number},
    chosenIso: string,
    isReturn: boolean,
    onShift: (delta: number) => void,
    onPick: (iso: string) => void,
  ): void {
    box.textContent = '';
    const titleH2 = document.createElement('h2');
    titleH2.textContent = headingText;
    box.appendChild(titleH2);

    const cal = buildCalendarMonth(ym.year, ym.month);
    const head = document.createElement('div');
    head.className = 'cal-head';

    const prevBtn = document.createElement('button');
    prevBtn.type = 'button';
    prevBtn.className = 'cal-nav-btn';
    prevBtn.setAttribute('data-lab-control', 'prev');
    prevBtn.setAttribute('aria-label', `Previous month (${headingText})`);
    prevBtn.textContent = 'Previous';
    prevBtn.onclick = () => onShift(-1);

    const monthSpan = document.createElement('span');
    monthSpan.className = 'cal-title';
    monthSpan.textContent = cal.monthLabel;

    const nextBtn = document.createElement('button');
    nextBtn.type = 'button';
    nextBtn.className = 'cal-nav-btn';
    nextBtn.setAttribute('data-lab-control', 'next');
    nextBtn.setAttribute('aria-label', `Next month (${headingText})`);
    nextBtn.textContent = 'Next';
    nextBtn.onclick = () => onShift(1);

    head.append(prevBtn, monthSpan, nextBtn);
    box.appendChild(head);

    const wkRow = document.createElement('div');
    wkRow.className = 'cal-weekdays';
    for (const wd of ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat']) {
      const s = document.createElement('span');
      s.textContent = wd;
      wkRow.appendChild(s);
    }
    box.appendChild(wkRow);

    const daysGrid = document.createElement('div');
    daysGrid.className = 'cal-days';
    for (let b = 0; b < cal.leadingBlanks; b++) {
      daysGrid.appendChild(document.createElement('span'));
    }
    for (const cell of cal.days) {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'day-btn' + (cell.iso === chosenIso ? ' is-chosen' : '');
      btn.setAttribute('data-lab-control', 'choose');
      btn.setAttribute('data-lab-item', cell.iso);
      btn.textContent = String(cell.day);
      if (isReturn && isReturnDateDisabled(cell.iso, departIso || null)) {
        btn.disabled = true;
      }
      btn.onclick = () => onPick(cell.iso);
      daysGrid.appendChild(btn);
    }
    box.appendChild(daysGrid);
  }

  function redrawCalendars(): void {
    drawCalendar(
      departWrap,
      'Depart',
      depCal,
      departIso,
      false,
      (delta) => {
        depCal = shiftYearMonth(depCal.year, depCal.month, delta);
        redrawCalendars();
      },
      (iso) => {
        departIso = iso;
        if (returnIso && isReturnDateDisabled(returnIso, departIso)) {
          returnIso = '';
        }
        redrawCalendars();
        syncStatus();
      },
    );
    drawCalendar(
      returnWrap,
      'Return',
      retCal,
      returnIso,
      true,
      (delta) => {
        retCal = shiftYearMonth(retCal.year, retCal.month, delta);
        redrawCalendars();
      },
      (iso) => {
        if (isReturnDateDisabled(iso, departIso || null)) return;
        returnIso = iso;
        redrawCalendars();
        syncStatus();
      },
    );
  }

  fromSelect.onchange = () => {
    selectedFrom = fromSelect.value;
    syncStatus();
  };
  toSelect.onchange = () => {
    selectedTo = toSelect.value;
    syncStatus();
  };

  redrawCalendars();
  syncStatus();
  sec.appendChild(form);
  root.replaceChildren(sec);
}

function renderResultsScreen(): void {
  const from = params.get('from') || '';
  const to = params.get('to') || '';
  const depart = params.get('depart') || '';
  const ret = params.get('return') || '';
  const tripQuery = makeTripQuery({from, to, depart, return: ret});

  const sec = document.createElement('section');
  sec.className = 'card';
  sec.setAttribute('data-lab-screen', 'results');

  const tripBar = document.createElement('div');
  tripBar.className = 'trip-bar';

  const tripTitle = document.createElement('div');
  const h1 = document.createElement('h1');
  h1.style.margin = '0 0 4px';
  const fromText = airportByCode[from]?.label || from;
  const toText = airportByCode[to]?.label || to;
  h1.textContent = `${fromText} to ${toText}`;
  const sub = document.createElement('div');
  sub.textContent = `Depart ${depart} · Return ${ret}`;
  tripTitle.append(h1, sub);

  const changeLink = document.createElement('a');
  changeLink.className = 'secondary-link';
  changeLink.href = siteHref(`/f/c03-fares/?${tripQuery}`);
  changeLink.setAttribute('data-lab-control', 'edit');
  changeLink.textContent = 'Change search';

  tripBar.append(tripTitle, changeLink);
  sec.appendChild(tripBar);

  const listBox = document.createElement('div');
  const loadingP = document.createElement('p');
  loadingP.textContent = 'Searching';
  listBox.appendChild(loadingP);
  sec.appendChild(listBox);

  root.replaceChildren(sec);

  lab.ask<Itinerary[]>('search', {from, to, depart, return: ret}).then(
    (itineraries) => {
      listBox.textContent = '';
      if (!itineraries.length) {
        const emptyP = document.createElement('p');
        emptyP.textContent = 'No itineraries found for those dates.';
        listBox.appendChild(emptyP);
        return;
      }
      for (const it of itineraries) {
        const row = document.createElement('div');
        row.className = 'itinerary-row';
        row.setAttribute('data-lab-item', it.id);

        const carrierDiv = document.createElement('div');
        carrierDiv.className = 'it-carrier';
        carrierDiv.textContent = carrierById[it.carrier]?.name || it.carrier;

        const legsDiv = document.createElement('div');
        legsDiv.className = 'it-legs';
        const outLine = document.createElement('div');
        outLine.className = 'it-leg';
        outLine.append('Outbound: ', formatLegText(it.out));
        const backLine = document.createElement('div');
        backLine.className = 'it-leg';
        backLine.append('Return: ', formatLegText(it.back));
        legsDiv.append(outLine, backLine);

        const priceBox = document.createElement('div');
        priceBox.className = 'it-price-box';
        const lowest = lowestAvailableBaseFare(it.fares);
        const priceDiv = document.createElement('div');
        priceDiv.className = 'it-from-price';
        priceDiv.textContent =
          lowest !== null ? `from ${formatFarePrice(lowest)}` : 'Sold out';

        const viewLink = document.createElement('a');
        viewLink.className = 'primary-btn';
        viewLink.href = siteHref(
          `/f/c03-fares/fare?${makeTripQuery({
            from,
            to,
            depart,
            return: ret,
            itinerary: it.id,
          })}`,
        );
        viewLink.setAttribute('data-lab-control', 'open');
        viewLink.textContent = 'View fares';

        priceBox.append(priceDiv, viewLink);
        row.append(carrierDiv, legsDiv, priceBox);
        listBox.appendChild(row);
      }
    },
    (err: {lab?: string}) => {
      lab.fact('error', err?.lab === 'network' ? 'network' : 'refused');
      listBox.textContent = 'We could not load itineraries right now.';
    },
  );
}

function renderFareScreen(): void {
  const from = params.get('from') || '';
  const to = params.get('to') || '';
  const depart = params.get('depart') || '';
  const ret = params.get('return') || '';
  const itineraryId = params.get('itinerary') || '';
  const tripQuery = makeTripQuery({from, to, depart, return: ret});

  const sec = document.createElement('section');
  sec.className = 'card';
  sec.setAttribute('data-lab-screen', 'fare');

  const h1 = document.createElement('h1');
  h1.textContent = 'Compare fare families';
  sec.appendChild(h1);

  const errBox = document.createElement('div');
  errBox.className = 'alert-box';
  errBox.hidden = true;
  sec.appendChild(errBox);

  const bodyBox = document.createElement('div');
  bodyBox.textContent = 'Loading itinerary…';
  sec.appendChild(bodyBox);

  const footer = document.createElement('div');
  footer.className = 'footer-links';

  const bagsLink = document.createElement('a');
  bagsLink.className = 'secondary-link';
  bagsLink.href = siteHref(
    `/f/c03-fares/bags?${makeTripQuery({from, to, depart, return: ret, itinerary: itineraryId})}`,
  );
  bagsLink.setAttribute('data-lab-control', 'open');
  bagsLink.textContent = 'Bag fees';

  const backLink = document.createElement('a');
  backLink.className = 'secondary-link';
  backLink.href = siteHref(`/f/c03-fares/results?${tripQuery}`);
  backLink.setAttribute('data-lab-control', 'back');
  backLink.textContent = 'Back to results';

  footer.append(bagsLink, backLink);
  sec.appendChild(footer);
  root.replaceChildren(sec);

  lab.ask<Itinerary[]>('search', {from, to, depart, return: ret}).then(
    (list) => {
      const it = list.find((item) => item.id === itineraryId);
      bodyBox.textContent = '';
      if (!it) {
        bodyBox.textContent = 'Itinerary not found.';
        return;
      }

      const carrierName = carrierById[it.carrier]?.name || it.carrier;
      const summary = document.createElement('div');
      summary.className = 'chosen-dates-line';
      const strongCarrier = document.createElement('strong');
      strongCarrier.textContent = `${carrierName} · ${airportByCode[from]?.label || from} ↔ ${airportByCode[to]?.label || to}`;
      const legOut = document.createElement('div');
      legOut.append('Outbound: ', formatLegText(it.out));
      const legBack = document.createElement('div');
      legBack.append('Return: ', formatLegText(it.back));
      summary.append(strongCarrier, legOut, legBack);
      bodyBox.appendChild(summary);

      const table = document.createElement('table');
      const thead = document.createElement('thead');
      thead.innerHTML =
        '<tr><th>Fare family</th><th>Base fare</th><th>Taxes and fees</th><th>Rules</th><th>Hold</th></tr>';
      table.appendChild(thead);

      const tbody = document.createElement('tbody');
      for (const fam of families) {
        const fareEntry = it.fares.find((f) => f.family === fam.id);
        const tr = document.createElement('tr');
        tr.setAttribute('data-lab-item', fam.id);

        const tdName = document.createElement('td');
        tdName.innerHTML = `<strong>${fam.name}</strong>`;

        const tdBase = document.createElement('td');
        const tdTaxes = document.createElement('td');
        if (fareEntry && fareEntry.available) {
          tdBase.textContent = formatFarePrice(fareEntry.base);
          tdTaxes.textContent = formatFarePrice(fareEntry.taxes);
        } else {
          tdBase.innerHTML = '<span class="sold-out">Sold out</span>';
          tdTaxes.textContent = '—';
        }

        const rulesTr = document.createElement('tr');
        rulesTr.className = 'rules-row';
        rulesTr.hidden = true;
        const rulesTd = document.createElement('td');
        rulesTd.colSpan = 5;
        rulesTr.appendChild(rulesTd);

        const tdRules = document.createElement('td');
        const rulesBtn = document.createElement('button');
        rulesBtn.type = 'button';
        rulesBtn.className = 'secondary-link';
        rulesBtn.setAttribute('data-lab-control', 'expand');
        rulesBtn.textContent = 'Fare rules';
        let loadedRules = false;
        rulesBtn.onclick = () => {
          if (!rulesTr.hidden && loadedRules) {
            rulesTr.hidden = true;
            return;
          }
          rulesTr.hidden = false;
          if (loadedRules) return;
          rulesTd.textContent = 'Loading fare rules…';
          lab
            .ask<FareRulesResponse>('rules', {
              from,
              to,
              depart,
              return: ret,
              itinerary: it.id,
              family: fam.id,
            })
            .then(
              (r) => {
                loadedRules = true;
                rulesTd.textContent = '';
                const cancelText = r.refundable
                  ? `Free cancellation until ${r.cancel_by}, ${r.cancel_zone}`
                  : 'Not refundable';
                const p1 = document.createElement('div');
                p1.textContent = `${fam.name} rules: ${cancelText}. Change fee: ${formatFarePrice(r.change_fee)}.`;
                const p2 = document.createElement('div');
                p2.textContent = r.bag_note;
                rulesTd.append(p1, p2);
              },
              (err: {lab?: string}) => {
                lab.fact('error', err?.lab === 'network' ? 'network' : 'refused');
                rulesTd.textContent = 'Could not load fare rules.';
              },
            );
        };
        tdRules.appendChild(rulesBtn);

        const tdHold = document.createElement('td');
        const holdBtn = document.createElement('button');
        holdBtn.type = 'button';
        holdBtn.className = 'primary-btn';
        holdBtn.setAttribute('data-lab-control', 'confirm');
        holdBtn.textContent = 'Hold this fare';
        holdBtn.disabled = !fareEntry || !fareEntry.available;
        holdBtn.onclick = () => {
          holdBtn.disabled = true;
          errBox.hidden = true;
          lab.records
            .add<HoldRecord>('holds', {
              from,
              to,
              depart,
              return: ret,
              itinerary: it.id,
              family: fam.id,
            })
            .then(
              (rec) => {
                const heldQuery = makeTripQuery({
                  ref: rec.ref,
                  from,
                  to,
                  depart,
                  return: ret,
                  carrier: carrierName,
                  family: fam.name,
                  base: fareEntry ? String(fareEntry.base) : '',
                  taxes: fareEntry ? String(fareEntry.taxes) : '',
                });
                window.location.href = siteHref(`/f/c03-fares/held?${heldQuery}`);
              },
              (err: {lab?: string; reason?: string}) => {
                holdBtn.disabled = false;
                errBox.hidden = false;
                if (err?.lab === 'network') {
                  lab.fact('error', 'network');
                  errBox.textContent =
                    'Connection lost before we received confirmation. Do not place another hold without checking.';
                } else {
                  lab.fact('error', 'refused');
                  errBox.textContent =
                    err?.reason === 'sold_out'
                      ? 'That fare family is sold out.'
                      : 'Could not hold this fare.';
                }
              },
            );
        };
        tdHold.appendChild(holdBtn);

        tr.append(tdName, tdBase, tdTaxes, tdRules, tdHold);
        tbody.append(tr, rulesTr);
      }
      table.appendChild(tbody);
      bodyBox.appendChild(table);
    },
    (err: {lab?: string}) => {
      lab.fact('error', err?.lab === 'network' ? 'network' : 'refused');
      bodyBox.textContent = 'Could not load itinerary details.';
    },
  );
}

function renderBagsScreen(): void {
  const bagFees = lab.data<BagFeeEntry[]>('bag_fees');
  const from = params.get('from') || '';
  const to = params.get('to') || '';
  const depart = params.get('depart') || '';
  const ret = params.get('return') || '';
  const itinerary = params.get('itinerary') || '';

  const sec = document.createElement('section');
  sec.className = 'card';
  sec.setAttribute('data-lab-screen', 'bags');

  const h1 = document.createElement('h1');
  h1.textContent = 'Checked bag fees, first bag, each way';
  sec.appendChild(h1);

  const table = document.createElement('table');
  const thead = document.createElement('thead');
  const headRow = document.createElement('tr');
  const thCarrier = document.createElement('th');
  thCarrier.textContent = 'Carrier';
  headRow.appendChild(thCarrier);
  for (const fam of families) {
    const th = document.createElement('th');
    th.textContent = fam.name;
    headRow.appendChild(th);
  }
  thead.appendChild(headRow);
  table.appendChild(thead);

  const tbody = document.createElement('tbody');
  for (const c of carriers) {
    const tr = document.createElement('tr');
    const tdCarrier = document.createElement('td');
    tdCarrier.innerHTML = `<strong>${c.name}</strong>`;
    tr.appendChild(tdCarrier);
    for (const fam of families) {
      const entry = bagFees.find((b) => b.carrier === c.id && b.family === fam.id);
      const td = document.createElement('td');
      const fee = entry ? entry.first_bag : 0;
      td.textContent = fee === 0 ? 'Included' : formatFarePrice(fee);
      tr.appendChild(td);
    }
    tbody.appendChild(tr);
  }
  table.appendChild(tbody);
  sec.appendChild(table);

  const backHref = itinerary
    ? siteHref(`/f/c03-fares/fare?${makeTripQuery({from, to, depart, return: ret, itinerary})}`)
    : from
      ? siteHref(`/f/c03-fares/results?${makeTripQuery({from, to, depart, return: ret})}`)
      : siteHref('/f/c03-fares/');

  const backLink = document.createElement('a');
  backLink.className = 'secondary-link';
  backLink.href = backHref;
  backLink.setAttribute('data-lab-control', 'back');
  backLink.textContent = 'Back';
  sec.appendChild(backLink);

  root.replaceChildren(sec);
}

function renderHeldScreen(): void {
  const ref = params.get('ref') || '';
  const from = params.get('from') || '';
  const to = params.get('to') || '';
  const depart = params.get('depart') || '';
  const ret = params.get('return') || '';
  const carrier = params.get('carrier') || '';
  const family = params.get('family') || '';
  const base = params.get('base');
  const taxes = params.get('taxes');

  const sec = document.createElement('section');
  sec.className = 'card';
  sec.setAttribute('data-lab-screen', 'held');

  const h1 = document.createElement('h1');
  h1.textContent = 'Fare held';
  sec.appendChild(h1);

  const refP = document.createElement('p');
  refP.innerHTML = `Hold reference: <strong>${ref}</strong>`;
  sec.appendChild(refP);

  const detailsP = document.createElement('p');
  const fromText = airportByCode[from]?.label || from;
  const toText = airportByCode[to]?.label || to;
  const priceLine =
    base !== null && base !== '' && taxes !== null && taxes !== ''
      ? ` · Base ${formatFarePrice(Number(base))} + Taxes ${formatFarePrice(Number(taxes))}`
      : '';
  detailsP.textContent = `${carrier} · ${family} (${fromText} to ${toText}, ${depart} – ${ret})${priceLine}`;
  sec.appendChild(detailsP);

  if (!ref) {
    lab.records.list<HoldRecord & {family?: string}>('holds').then((holds) => {
      const latest = holds[holds.length - 1];
      if (latest) {
        refP.innerHTML = `Hold reference: <strong>${latest.ref}</strong>`;
        if (latest.family && familyById[latest.family]) {
          detailsP.textContent = `Fare family: ${familyById[latest.family].name}`;
        }
      }
    });
  }

  root.replaceChildren(sec);
}

if (pathname.endsWith('/results')) {
  renderResultsScreen();
} else if (pathname.endsWith('/fare')) {
  renderFareScreen();
} else if (pathname.endsWith('/bags')) {
  renderBagsScreen();
} else if (pathname.endsWith('/held')) {
  renderHeldScreen();
} else {
  renderSearchScreen();
}
