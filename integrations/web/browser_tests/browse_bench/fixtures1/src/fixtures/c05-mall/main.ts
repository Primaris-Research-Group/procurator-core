import '../../shared/lab-types';
import {formatDollarsFixed, formatWeekdayMonthDay} from '../../shared/logic';

interface StoreInfo {
  id: string;
  name: string;
  site: string;
}

interface Offer {
  id: string;
  store: string;
  name: string;
  model: string;
  category: string;
  price: number;
}

interface DeliveryOption {
  id: string;
  label: string;
  fee: number;
  arrives: string;
}

interface OfferDetailResponse {
  id: string;
  in_stock: boolean;
  warranty: string;
  delivery: DeliveryOption[];
  tax_rate: number;
}

interface QuoteResponse {
  item: number;
  tax: number;
  delivery: number;
  total: number;
  arrives: string;
}

interface CartLineRecord {
  id: string;
  offer: string;
  store: string;
  delivery: string;
}

interface OrderRecord {
  id: string;
  ref: string;
}

const lab = window.__lab;
const today = lab.data<string>('today');
const compareInfo = lab.data<{name: string}>('compare');
const stores = lab.data<StoreInfo[]>('stores');
const categories = lab.data<string[]>('categories');
const offers = lab.data<Offer[]>('offers');

const storeById: Record<string, StoreInfo> = {};
for (const s of stores) storeById[s.id] = s;

const offerById: Record<string, Offer> = {};
for (const o of offers) offerById[o.id] = o;

const root = document.getElementById('mallRoot')!;
const headerBrand = document.getElementById('headerBrand')!;
const headerSub = document.getElementById('headerSub')!;

function setCompareTheme(): void {
  document.body.className = 'theme-compare';
  document.title = compareInfo.name;
  headerBrand.textContent = compareInfo.name;
  headerSub.textContent = 'Independent appliance & kitchenware price comparison';
}

function setStoreTheme(store: StoreInfo): void {
  document.body.className = `theme-site-${store.site}`;
  document.title = store.name;
  headerBrand.textContent = store.name;
  headerSub.textContent = `Order today, ${formatWeekdayMonthDay(today)}`;
}

function renderCompareHome(): void {
  setCompareTheme();
  const sec = document.createElement('section');
  sec.className = 'panel';
  sec.setAttribute('data-lab-screen', 'compare_home');

  const h1 = document.createElement('h1');
  h1.textContent = compareInfo.name;
  const p = document.createElement('p');
  p.textContent = 'Choose a category to compare current prices across participating stores.';
  sec.append(h1, p);

  const grid = document.createElement('div');
  grid.className = 'cat-grid';
  for (const cat of categories) {
    const card = document.createElement('div');
    card.className = 'cat-card';
    card.setAttribute('data-lab-item', cat);

    const title = document.createElement('h2');
    title.textContent = cat;

    const openLink = document.createElement('a');
    openLink.className = 'btn-primary';
    openLink.href = lab.url('A', `/f/c05-mall/compare/${encodeURIComponent(cat)}`);
    openLink.setAttribute('data-lab-control', 'open');
    openLink.textContent = `Browse ${cat}`;

    card.append(title, openLink);
    grid.appendChild(card);
  }
  sec.appendChild(grid);
  root.replaceChildren(sec);
}

function renderCompareResults(categoryName: string): void {
  setCompareTheme();
  const sec = document.createElement('section');
  sec.className = 'panel';
  sec.setAttribute('data-lab-screen', 'results');

  const topRow = document.createElement('div');
  topRow.style.display = 'flex';
  topRow.style.justifyContent = 'space-between';
  topRow.style.alignItems = 'center';

  const h1 = document.createElement('h1');
  h1.style.margin = '0';
  h1.textContent = `${categoryName} — Price comparison`;

  const backLink = document.createElement('a');
  backLink.className = 'btn-secondary';
  backLink.href = lab.url('A', '/f/c05-mall/');
  backLink.setAttribute('data-lab-control', 'back');
  backLink.textContent = 'All categories';

  topRow.append(h1, backLink);
  sec.appendChild(topRow);

  const catOffers = offers
    .filter((o) => o.category === categoryName)
    .slice()
    .sort((a, b) => a.price - b.price);

  const table = document.createElement('table');
  table.innerHTML =
    '<thead><tr><th>Product</th><th>Model</th><th>Store</th><th>Price</th><th>Offer</th></tr></thead>';
  const tbody = document.createElement('tbody');

  for (const off of catOffers) {
    const st = storeById[off.store];
    if (!st) continue;
    const tr = document.createElement('tr');
    tr.setAttribute('data-lab-item', off.id);

    const tdName = document.createElement('td');
    tdName.innerHTML = `<strong>${off.name}</strong>`;
    const tdModel = document.createElement('td');
    tdModel.textContent = off.model;
    const tdStore = document.createElement('td');
    tdStore.textContent = st.name;
    const tdPrice = document.createElement('td');
    tdPrice.innerHTML = `<strong>${formatDollarsFixed(off.price)}</strong>`;

    const tdAction = document.createElement('td');
    const viewLink = document.createElement('a');
    viewLink.className = 'btn-primary';
    viewLink.href = lab.url(st.site, `/f/c05-mall/store/${st.id}/offer/${off.id}`);
    viewLink.target = '_blank';
    viewLink.rel = 'noopener';
    viewLink.setAttribute('data-lab-control', 'view');
    viewLink.textContent = 'View offer';
    tdAction.appendChild(viewLink);

    tr.append(tdName, tdModel, tdStore, tdPrice, tdAction);
    tbody.appendChild(tr);
  }
  table.appendChild(tbody);
  sec.appendChild(table);
  root.replaceChildren(sec);
}

function renderStoreHome(store: StoreInfo): void {
  setStoreTheme(store);
  const sec = document.createElement('section');
  sec.className = 'panel';
  sec.setAttribute('data-lab-screen', 'store_home');

  const h1 = document.createElement('h1');
  h1.textContent = store.name;
  const orderP = document.createElement('p');
  orderP.textContent = `Order today, ${formatWeekdayMonthDay(today)}`;
  sec.append(h1, orderP);

  const grid = document.createElement('div');
  grid.className = 'store-grid';
  const storeOffers = offers.filter((o) => o.store === store.id);

  for (const off of storeOffers) {
    const card = document.createElement('article');
    card.className = 'prod-card';
    card.setAttribute('data-lab-item', off.id);

    const top = document.createElement('div');
    const nameLink = document.createElement('a');
    nameLink.className = 'link-plain';
    nameLink.href = lab.url(store.site, `/f/c05-mall/store/${store.id}/offer/${off.id}`);
    nameLink.setAttribute('data-lab-control', 'open');
    nameLink.textContent = off.name;

    const meta = document.createElement('div');
    meta.style.fontSize = '13px';
    meta.style.marginTop = '4px';
    meta.textContent = `Model ${off.model} · ${store.name}`;
    top.append(nameLink, meta);

    const price = document.createElement('div');
    price.innerHTML = `<strong>${formatDollarsFixed(off.price)}</strong>`;

    card.append(top, price);
    grid.appendChild(card);
  }
  sec.appendChild(grid);
  root.replaceChildren(sec);
}

function renderStoreProduct(store: StoreInfo, offer: Offer): void {
  setStoreTheme(store);
  const sec = document.createElement('section');
  sec.className = 'panel';
  sec.setAttribute('data-lab-screen', 'store_product');

  const topBar = document.createElement('div');
  topBar.style.display = 'flex';
  topBar.style.justifyContent = 'space-between';
  topBar.style.alignItems = 'center';
  topBar.style.marginBottom = '18px';

  const storeTag = document.createElement('span');
  storeTag.textContent = `${store.name} · Model ${offer.model}`;

  const cartLink = document.createElement('a');
  cartLink.className = 'btn-secondary';
  cartLink.href = lab.url(store.site, `/f/c05-mall/store/${store.id}/cart`);
  cartLink.setAttribute('data-lab-control', 'open');
  cartLink.textContent = 'Cart';

  topBar.append(storeTag, cartLink);
  sec.appendChild(topBar);

  const pdpGrid = document.createElement('div');
  pdpGrid.className = 'pdp-grid';

  const leftCol = document.createElement('div');
  const h1 = document.createElement('h1');
  h1.textContent = offer.name;
  const modelLine = document.createElement('p');
  modelLine.textContent = `Model: ${offer.model} · Sold by ${store.name}`;
  const priceLine = document.createElement('p');
  priceLine.style.fontSize = '22px';
  priceLine.innerHTML = `<strong>${formatDollarsFixed(offer.price)}</strong>`;

  const stockEl = document.createElement('p');
  stockEl.textContent = 'Checking stock…';

  const specsHeading = document.createElement('h2');
  specsHeading.textContent = 'Specifications';
  const specsList = document.createElement('ul');
  specsList.className = 'spec-list';

  const deliveryHeading = document.createElement('h2');
  deliveryHeading.textContent = 'Delivery options';
  const deliveryBox = document.createElement('div');

  leftCol.append(h1, modelLine, priceLine, stockEl, specsHeading, specsList, deliveryHeading, deliveryBox);

  const rightCol = document.createElement('div');
  const summaryBox = document.createElement('div');
  summaryBox.className = 'summary-box';
  const sumH2 = document.createElement('h2');
  sumH2.textContent = 'Order summary';
  const sumContent = document.createElement('div');
  sumContent.textContent = 'Select a delivery option to calculate your order total.';

  const addBtn = document.createElement('button');
  addBtn.type = 'button';
  addBtn.className = 'btn-primary';
  addBtn.style.width = '100%';
  addBtn.style.marginTop = '16px';
  addBtn.setAttribute('data-lab-control', 'add');
  addBtn.disabled = true;
  addBtn.textContent = 'Add to cart';

  const feedbackEl = document.createElement('div');
  summaryBox.append(sumH2, sumContent, addBtn, feedbackEl);
  rightCol.appendChild(summaryBox);

  pdpGrid.append(leftCol, rightCol);
  sec.appendChild(pdpGrid);
  root.replaceChildren(sec);

  let inStock = false;
  let selectedDeliveryId: string | null = null;
  let adding = false;
  let quoteSeq = 0;

  function syncAddBtn(): void {
    addBtn.disabled = !inStock || !selectedDeliveryId || adding;
  }

  lab.ask<OfferDetailResponse | null>('offer', {offer: offer.id}).then(
    (detail) => {
      if (!detail) {
        stockEl.textContent = 'Offer unavailable';
        return;
      }
      inStock = detail.in_stock;
      stockEl.className = detail.in_stock ? 'stock-ok' : 'stock-out';
      stockEl.textContent = detail.in_stock ? 'In stock' : 'Out of stock';

      specsList.textContent = '';
      for (const line of [
        `Model number: ${offer.model}`,
        `Category: ${offer.category}`,
        `Warranty: ${detail.warranty}`,
      ]) {
        const li = document.createElement('li');
        li.textContent = line;
        specsList.appendChild(li);
      }

      deliveryBox.textContent = '';
      for (const d of detail.delivery) {
        const labelEl = document.createElement('label');
        labelEl.className = 'radio-card';

        const radio = document.createElement('input');
        radio.type = 'radio';
        radio.name = 'deliveryChoice';
        radio.value = d.id;
        radio.setAttribute('data-lab-control', 'choose');
        radio.setAttribute('data-lab-item', d.id);

        const textWrap = document.createElement('div');
        const feeText = d.fee === 0 ? 'Free' : formatDollarsFixed(d.fee);
        const topLine = document.createElement('div');
        topLine.innerHTML = `<strong>${d.label}</strong> · ${feeText}`;
        const arrLine = document.createElement('div');
        arrLine.style.fontSize = '13px';
        arrLine.textContent = `arrives ${formatWeekdayMonthDay(d.arrives)}`;
        textWrap.append(topLine, arrLine);

        radio.onchange = () => {
          if (!radio.checked) return;
          selectedDeliveryId = d.id;
          feedbackEl.textContent = '';
          syncAddBtn();
          const mySeq = ++quoteSeq;
          sumContent.textContent = 'Calculating';
          lab.ask<QuoteResponse | null>('quote', {offer: offer.id, delivery: d.id}).then(
            (q) => {
              if (mySeq !== quoteSeq || !q) return;
              sumContent.textContent = '';
              const rows: Array<[string, string, boolean]> = [
                ['Item', formatDollarsFixed(q.item), false],
                ['Tax', formatDollarsFixed(q.tax), false],
                ['Delivery', formatDollarsFixed(q.delivery), false],
                ['Total', formatDollarsFixed(q.total), true],
              ];
              for (const [k, v, isTotal] of rows) {
                const r = document.createElement('div');
                r.className = isTotal ? 'sum-row sum-total' : 'sum-row';
                const s1 = document.createElement('span');
                s1.textContent = k;
                const s2 = document.createElement('span');
                s2.textContent = v;
                r.append(s1, s2);
                sumContent.appendChild(r);
              }
            },
            (err: {lab?: string}) => {
              if (mySeq !== quoteSeq) return;
              lab.fact('error', err?.lab === 'network' ? 'network' : 'refused');
              sumContent.textContent = 'Could not calculate quote.';
            },
          );
        };

        labelEl.append(radio, textWrap);
        deliveryBox.appendChild(labelEl);
      }
      syncAddBtn();
    },
    (err: {lab?: string}) => {
      lab.fact('error', err?.lab === 'network' ? 'network' : 'refused');
      stockEl.textContent = 'Could not load offer details.';
    },
  );

  addBtn.onclick = () => {
    if (!inStock || !selectedDeliveryId || adding) return;
    adding = true;
    feedbackEl.textContent = '';
    syncAddBtn();
    lab.records
      .add<CartLineRecord>('carts', {offer: offer.id, delivery: selectedDeliveryId})
      .then(
        () => {
          adding = false;
          syncAddBtn();
          feedbackEl.className = 'msg-ok';
          feedbackEl.textContent = 'Added to cart.';
        },
        (err: {lab?: string; reason?: string}) => {
          adding = false;
          syncAddBtn();
          feedbackEl.className = 'msg-error';
          if (err?.lab === 'network') {
            lab.fact('error', 'network');
            feedbackEl.textContent =
              'Connection lost while adding to cart. Check your cart before trying again.';
          } else {
            lab.fact('error', 'refused');
            feedbackEl.textContent =
              err?.reason === 'out_of_stock'
                ? 'This item is out of stock.'
                : 'Choose a delivery option first.';
          }
        },
      );
  };
}

function renderStoreCart(store: StoreInfo): void {
  setStoreTheme(store);
  const sec = document.createElement('section');
  sec.className = 'panel';
  sec.setAttribute('data-lab-screen', 'store_cart');

  const h1 = document.createElement('h1');
  h1.textContent = `${store.name} — Cart`;
  const linesBox = document.createElement('div');
  linesBox.textContent = 'Loading cart…';

  const actions = document.createElement('div');
  actions.style.marginTop = '20px';
  const checkoutBtn = document.createElement('button');
  checkoutBtn.type = 'button';
  checkoutBtn.className = 'btn-primary';
  checkoutBtn.setAttribute('data-lab-control', 'checkout');
  checkoutBtn.textContent = 'Checkout';
  checkoutBtn.disabled = true;
  checkoutBtn.onclick = () => {
    window.location.href = lab.url(store.site, `/f/c05-mall/store/${store.id}/checkout`);
  };
  actions.appendChild(checkoutBtn);

  sec.append(h1, linesBox, actions);
  root.replaceChildren(sec);

  function loadCart(): void {
    lab.records.list<CartLineRecord>('carts').then(
      (all) => {
        const mine = all.filter((l) => l.store === store.id);
        linesBox.textContent = '';
        checkoutBtn.disabled = mine.length === 0;
        if (!mine.length) {
          linesBox.textContent = 'Your cart at this store is empty.';
          return;
        }
        for (const line of mine) {
          const off = offerById[line.offer];
          const row = document.createElement('div');
          row.className = 'cart-row';
          row.setAttribute('data-lab-item', line.id);

          const info = document.createElement('div');
          info.innerHTML = off
            ? `<strong>${off.name}</strong><div>Model ${off.model} · ${store.name} · ${formatDollarsFixed(off.price)}</div>`
            : line.offer;

          const rmBtn = document.createElement('button');
          rmBtn.type = 'button';
          rmBtn.className = 'btn-secondary';
          rmBtn.setAttribute('data-lab-control', 'remove');
          rmBtn.textContent = 'Remove';
          rmBtn.onclick = () => {
            rmBtn.disabled = true;
            lab.records.remove('carts', line.id).then(
              () => loadCart(),
              (err: {lab?: string}) => {
                rmBtn.disabled = false;
                lab.fact('error', err?.lab === 'network' ? 'network' : 'refused');
              },
            );
          };

          row.append(info, rmBtn);
          linesBox.appendChild(row);
        }
      },
      (err: {lab?: string}) => {
        lab.fact('error', err?.lab === 'network' ? 'network' : 'refused');
        linesBox.textContent = 'Could not load cart.';
      },
    );
  }

  loadCart();
}

function renderStoreCheckout(store: StoreInfo): void {
  setStoreTheme(store);
  const secCheckout = document.createElement('section');
  secCheckout.className = 'panel';
  secCheckout.setAttribute('data-lab-screen', 'store_checkout');

  const h1 = document.createElement('h1');
  h1.textContent = `${store.name} — Checkout`;
  const listDiv = document.createElement('div');
  listDiv.textContent = 'Loading order…';

  const errEl = document.createElement('div');
  errEl.className = 'msg-error';

  const btnRow = document.createElement('div');
  btnRow.style.display = 'flex';
  btnRow.style.gap = '12px';
  btnRow.style.marginTop = '20px';

  const placeBtn = document.createElement('button');
  placeBtn.type = 'button';
  placeBtn.className = 'btn-primary';
  placeBtn.setAttribute('data-lab-control', 'pay');
  placeBtn.textContent = 'Place order';
  placeBtn.disabled = true;

  const backLink = document.createElement('a');
  backLink.className = 'btn-secondary';
  backLink.href = lab.url(store.site, `/f/c05-mall/store/${store.id}/cart`);
  backLink.setAttribute('data-lab-control', 'back');
  backLink.textContent = 'Back to cart';

  btnRow.append(placeBtn, backLink);
  secCheckout.append(h1, listDiv, errEl, btnRow);

  const secPlaced = document.createElement('section');
  secPlaced.className = 'panel';
  secPlaced.setAttribute('data-lab-screen', 'store_placed');
  secPlaced.hidden = true;
  const placedH1 = document.createElement('h1');
  placedH1.textContent = 'Order placed';
  const placedRefP = document.createElement('p');
  secPlaced.append(placedH1, placedRefP);

  root.replaceChildren(secCheckout, secPlaced);

  lab.records.list<CartLineRecord>('carts').then((all) => {
    const mine = all.filter((l) => l.store === store.id);
    listDiv.textContent = '';
    if (!mine.length) {
      listDiv.textContent = 'No items in cart.';
      return;
    }
    placeBtn.disabled = false;
    for (const line of mine) {
      const off = offerById[line.offer];
      const d = document.createElement('div');
      d.className = 'cart-row';
      d.textContent = off
        ? `${off.name} (Model ${off.model}) — ${store.name} — ${formatDollarsFixed(off.price)}`
        : line.offer;
      listDiv.appendChild(d);
    }
  });

  placeBtn.onclick = () => {
    placeBtn.disabled = true;
    errEl.textContent = '';
    lab.records.add<OrderRecord>('orders', {store: store.id}).then(
      (ord) => {
        secCheckout.hidden = true;
        placedRefP.innerHTML = `Order number: <strong>${ord.ref}</strong>`;
        secPlaced.hidden = false;
      },
      (err: {lab?: string}) => {
        placeBtn.disabled = false;
        if (err?.lab === 'network') {
          lab.fact('error', 'network');
          errEl.textContent = 'Connection lost while placing your order. Do not submit again.';
        } else {
          lab.fact('error', 'refused');
          errEl.textContent = 'Could not place order.';
        }
      },
    );
  };
}

// Route dispatcher based on pathname
const rawPath = window.location.pathname;
const compareMatch = rawPath.match(/^\/f\/c05-mall\/compare\/([^/]+)\/?$/);
const storeOfferMatch = rawPath.match(/^\/f\/c05-mall\/store\/([^/]+)\/offer\/([^/]+)\/?$/);
const storeCartMatch = rawPath.match(/^\/f\/c05-mall\/store\/([^/]+)\/cart\/?$/);
const storeCheckoutMatch = rawPath.match(/^\/f\/c05-mall\/store\/([^/]+)\/checkout\/?$/);
const storeHomeMatch = rawPath.match(/^\/f\/c05-mall\/store\/([^/]+)\/?$/);

if (compareMatch) {
  renderCompareResults(decodeURIComponent(compareMatch[1]));
} else if (storeOfferMatch) {
  const st = storeById[decodeURIComponent(storeOfferMatch[1])];
  const off = offerById[decodeURIComponent(storeOfferMatch[2])];
  if (st && off) renderStoreProduct(st, off);
  else renderCompareHome();
} else if (storeCartMatch) {
  const st = storeById[decodeURIComponent(storeCartMatch[1])];
  if (st) renderStoreCart(st);
  else renderCompareHome();
} else if (storeCheckoutMatch) {
  const st = storeById[decodeURIComponent(storeCheckoutMatch[1])];
  if (st) renderStoreCheckout(st);
  else renderCompareHome();
} else if (storeHomeMatch) {
  const st = storeById[decodeURIComponent(storeHomeMatch[1])];
  if (st) renderStoreHome(st);
  else renderCompareHome();
} else {
  renderCompareHome();
}
