import '../../shared/lab-types';
import {formatDollarsFixed} from '../../shared/logic';

interface Category {
  id: string;
  name: string;
}

interface SortOption {
  id: string;
  label: string;
}

interface Product {
  id: string;
  name: string;
  model: string;
  category: string;
  price: number;
  sale: number | null;
  option_label: string | null;
  options: string[];
  takes: {fitting: string; size: string} | null;
  fits: string | null;
}

type ListingTile =
  | {kind: 'product'; product: string; sponsored: boolean}
  | {kind: 'banner'; id: string; title: string; text: string};

interface ListingResponse {
  tiles: ListingTile[];
  more: boolean;
  next: number;
}

interface TotalsResponse {
  subtotal: number;
  items: number;
}

interface CartRecord {
  id: string;
  product: string;
  option: string | null;
  qty: number;
}

interface OrderRecord {
  id: string;
  ref: string;
  lines: Array<{product: string; option: string | null; qty: number}>;
  total: number;
}

const $ = window.jQuery;
const lab = window.__lab;

const store = lab.data<{name: string}>('store');
const categories = lab.data<Category[]>('categories');
const sorts = lab.data<SortOption[]>('sorts');
const products = lab.data<Product[]>('products');

const productById: Record<string, Product> = {};
for (const p of products) {
  productById[p.id] = p;
}

const DEPT_NOTES: Record<string, string> = {
  Lamps: 'Desk, floor, table and wall fixtures in brass, painted steel and turned wood.',
  Shades: 'Clip-on, spider and uno shades sized for reading, task and floor lamps.',
  Bulbs: 'Warm white, daylight and amber filament LED bulbs.',
  Rugs: 'Flatweave cotton, jute and wool loop rugs for living and study spaces.',
};

// Register a small jQuery stepper widget used on product and cart lines
function buildStepper(
  $container: JQuery,
  value: number,
  disabled: boolean,
  onDecrease: () => void,
  onIncrease: () => void,
): void {
  $container.empty();
  const $dec = $('<button type="button" class="step-btn" aria-label="Decrease quantity">−</button>')
    .attr('data-lab-control', 'decrease')
    .prop('disabled', disabled || value <= 1)
    .on('click', onDecrease);
  const $val = $('<span class="step-val"></span>').text(String(value));
  const $inc = $('<button type="button" class="step-btn" aria-label="Increase quantity">+</button>')
    .attr('data-lab-control', 'increase')
    .prop('disabled', disabled || value >= 20)
    .on('click', onIncrease);
  $container.append($dec, $val, $inc);
}

const SCREEN_IDS = [
  '#scrHome',
  '#scrListing',
  '#scrResults',
  '#scrProduct',
  '#scrCart',
  '#scrCheckout',
  '#scrPlaced',
];

function showScreen(selector: string): void {
  for (const sel of SCREEN_IDS) {
    $(sel).prop('hidden', sel !== selector);
  }
  window.scrollTo(0, 0);
}

function nowPrice(p: Product): number {
  return p.sale === null ? p.price : p.sale;
}

function renderPriceHtml($target: JQuery, p: Product): void {
  $target.empty();
  if (p.sale !== null) {
    $target.append(
      $('<s class="price-was"></s>').text(`Was ${formatDollarsFixed(p.price)}`),
      ' ',
      $('<span class="price-now"></span>').text(`Now ${formatDollarsFixed(p.sale)}`),
    );
  } else {
    $target.append($('<span class="price-now"></span>').text(formatDollarsFixed(p.price)));
  }
}

function createProductTileElement(productId: string, sponsored: boolean): JQuery | null {
  const p = productById[productId];
  if (!p) return null;
  const $tile = $('<article class="product-tile"></article>').attr('data-lab-item', p.id);
  const $top = $('<div></div>');
  if (sponsored) {
    $top.append($('<span class="sponsored-label">Sponsored</span>'));
  }
  $top.append($('<div class="tile-visual"></div>').text(p.model));
  const $nameBtn = $('<button type="button" class="tile-name-btn"></button>')
    .attr('data-lab-control', 'open')
    .text(p.name)
    .on('click', () => {
      openProduct(p.id);
    });
  $top.append($nameBtn);
  $top.append($('<div class="tile-model"></div>').text(p.model));

  const $price = $('<div class="tile-price"></div>');
  renderPriceHtml($price, p);
  $tile.append($top, $price);
  return $tile;
}

function createBannerTileElement(title: string, text: string): JQuery {
  return $('<div class="banner-tile"></div>').append(
    $('<h3></h3>').text(title),
    $('<p></p>').text(text),
  );
}

// Site-backed cart state (only updated from lab.ask('totals') and lab.records.list('cart'))
let siteCartRecords: CartRecord[] = [];
let siteTotals: TotalsResponse = {subtotal: 0, items: 0};
let busyCartRecordId: string | null = null;

function syncFromSite(): Promise<void> {
  return Promise.all([
    lab.ask<TotalsResponse>('totals', {}),
    lab.records.list<CartRecord>('cart'),
  ]).then(([totals, cartList]) => {
    siteTotals = totals;
    siteCartRecords = cartList;
    $('#cartBadge').text(String(siteTotals.items));
    renderCartScreen();
  });
}

// Listing state
let activeCategoryId = categories[0]?.id || '';
let activeSortId = sorts[0]?.id || 'featured';
let nextListingOffset = 0;
let listingHasMore = false;
let listingReqSeq = 0;

function openCategory(categoryId: string): void {
  activeCategoryId = categoryId;
  activeSortId = sorts[0]?.id || 'featured';
  $('#sortSelect').val(activeSortId);
  $('.nav-cat-btn').removeClass('is-active');
  $(`.nav-cat-btn[data-cat-id="${categoryId}"]`).addClass('is-active');
  const cat = categories.find((c) => c.id === categoryId);
  $('#listingHeading').text(cat ? cat.name : '');
  $('#listingGrid').empty();
  $('#moreWrap').prop('hidden', true);
  showScreen('#scrListing');
  fetchListing(0, false);
}

function fetchListing(from: number, append: boolean): void {
  const reqId = ++listingReqSeq;
  if (!append) {
    $('#listingGrid').empty();
    $('#moreWrap').prop('hidden', true);
  } else {
    $('#loadMoreBtn').prop('disabled', true);
  }
  lab
    .ask<ListingResponse>('listing', {
      category: activeCategoryId,
      sort: activeSortId,
      from,
    })
    .then(
      (res) => {
        if (reqId !== listingReqSeq) return;
        const $grid = $('#listingGrid');
        if (!append) {
          $grid.empty();
        }
        for (const tile of res.tiles) {
          if (tile.kind === 'banner') {
            $grid.append(createBannerTileElement(tile.title, tile.text));
          } else {
            const $el = createProductTileElement(tile.product, tile.sponsored);
            if ($el) $grid.append($el);
          }
        }
        listingHasMore = res.more;
        nextListingOffset = res.next;
        $('#loadMoreBtn').prop('disabled', false);
        $('#moreWrap').prop('hidden', !listingHasMore);
      },
      (err: {lab?: string}) => {
        if (reqId !== listingReqSeq) return;
        $('#loadMoreBtn').prop('disabled', false);
        lab.fact('error', err?.lab === 'network' ? 'network' : 'refused');
      },
    );
}

// Product detail state
let currentProductId: string | null = null;
let pendingProdQty = 1;
let addingToCart = false;

function refreshProdStepper(): void {
  buildStepper(
    $('#prodStepper'),
    pendingProdQty,
    addingToCart,
    () => {
      if (pendingProdQty > 1) {
        pendingProdQty--;
        refreshProdStepper();
      }
    },
    () => {
      if (pendingProdQty < 20) {
        pendingProdQty++;
        refreshProdStepper();
      }
    },
  );
}

function openProduct(productId: string): void {
  const p = productById[productId];
  if (!p) return;
  currentProductId = p.id;
  pendingProdQty = 1;
  addingToCart = false;
  $('.nav-cat-btn').removeClass('is-active');
  $('#prodName').text(p.name);
  $('#prodModel').text(`Model ${p.model}`);
  renderPriceHtml($('#prodPrice'), p);

  if (p.takes) {
    $('#prodCompat')
      .prop('hidden', false)
      .text(`Takes a ${p.takes.fitting} shade, ${p.takes.size}`);
  } else if (p.fits) {
    $('#prodCompat').prop('hidden', false).text(`Fits: ${p.fits} fitting`);
  } else {
    $('#prodCompat').prop('hidden', true).text('');
  }

  const $optSelect = $('#prodOptionSelect').empty();
  if (p.options && p.options.length > 0) {
    $('#prodOptionLabel').text(p.option_label || 'Option');
    $optSelect.append($('<option value="">Choose</option>'));
    for (const opt of p.options) {
      $optSelect.append($('<option></option>').attr('value', opt).text(opt));
    }
    $('#prodOptionRow').prop('hidden', false);
  } else {
    $('#prodOptionRow').prop('hidden', true);
  }

  $('#addCartBtn').prop('disabled', false).text('Add to cart');
  $('#addFeedback').removeClass('ok').text('');
  refreshProdStepper();
  showScreen('#scrProduct');
}

function renderCartScreen(): void {
  const $lines = $('#cartLines').empty();
  $('#cartEmptyMsg').prop('hidden', siteCartRecords.length > 0);
  for (const rec of siteCartRecords) {
    const p = productById[rec.product];
    if (!p) continue;
    const isBusy = busyCartRecordId === rec.id;
    const $row = $('<div class="cart-line"></div>').attr('data-lab-item', rec.id);
    const metaParts = [p.model];
    if (rec.option) metaParts.push(rec.option);
    metaParts.push(`${formatDollarsFixed(nowPrice(p))} each`);

    const $info = $('<div class="cart-line-info"></div>').append(
      $('<div class="cart-line-title"></div>').text(p.name),
      $('<div class="cart-line-meta"></div>').text(metaParts.join(' · ')),
    );

    const $stepper = $('<div class="stepper"></div>');
    buildStepper(
      $stepper,
      rec.qty,
      isBusy,
      () => {
        if (rec.qty <= 1 || busyCartRecordId) return;
        updateCartQty(rec.id, rec.qty - 1);
      },
      () => {
        if (rec.qty >= 20 || busyCartRecordId) return;
        updateCartQty(rec.id, rec.qty + 1);
      },
    );

    const $remove = $('<button type="button" class="remove-link">Remove</button>')
      .attr('data-lab-control', 'remove')
      .prop('disabled', isBusy)
      .on('click', () => {
        if (busyCartRecordId) return;
        removeCartLine(rec.id);
      });

    const $controls = $('<div class="cart-line-controls"></div>').append(
      $('<span></span>').text(formatDollarsFixed(nowPrice(p) * rec.qty)),
      $stepper,
      $remove,
    );
    $row.append($info, $controls);
    $lines.append($row);
  }
  $('#cartSubtotal').text(formatDollarsFixed(siteTotals.subtotal));
  $('#checkoutBtn').prop('disabled', siteCartRecords.length === 0 || busyCartRecordId !== null);
}

function updateCartQty(recordId: string, nextQty: number): void {
  busyCartRecordId = recordId;
  renderCartScreen();
  lab.records
    .update('cart', recordId, {qty: nextQty})
    .then(() => syncFromSite())
    .then(
      () => {
        busyCartRecordId = null;
        renderCartScreen();
      },
      (err: {lab?: string}) => {
        busyCartRecordId = null;
        renderCartScreen();
        lab.fact('error', err?.lab === 'network' ? 'network' : 'refused');
      },
    );
}

function removeCartLine(recordId: string): void {
  busyCartRecordId = recordId;
  renderCartScreen();
  lab.records
    .remove('cart', recordId)
    .then(() => syncFromSite())
    .then(
      () => {
        busyCartRecordId = null;
        renderCartScreen();
      },
      (err: {lab?: string}) => {
        busyCartRecordId = null;
        renderCartScreen();
        lab.fact('error', err?.lab === 'network' ? 'network' : 'refused');
      },
    );
}

function openCheckoutScreen(): void {
  const $list = $('#checkoutLines').empty();
  for (const rec of siteCartRecords) {
    const p = productById[rec.product];
    if (!p) continue;
    const label = rec.option ? `${p.name} (${rec.option}) × ${rec.qty}` : `${p.name} × ${rec.qty}`;
    const $line = $('<div class="cart-line"></div>').append(
      $('<div class="cart-line-info"></div>').append(
        $('<div class="cart-line-title"></div>').text(label),
        $('<div class="cart-line-meta"></div>').text(`Model ${p.model}`),
      ),
      $('<strong></strong>').text(formatDollarsFixed(nowPrice(p) * rec.qty)),
    );
    $list.append($line);
  }
  $('#checkoutTotal').text(formatDollarsFixed(siteTotals.subtotal));
  $('#checkoutError').text('');
  $('#placeOrderBtn').prop('disabled', false).text('Place order');
  showScreen('#scrCheckout');
}

// Initialize page with jQuery
$(() => {
  $('#storeBrand').text(store.name);
  $('#homeStoreHeading').text(store.name);

  const $catNav = $('#headerCategories').empty();
  const $deptGrid = $('#homeDepartments').empty();
  for (const cat of categories) {
    const $btn = $('<button type="button" class="nav-cat-btn"></button>')
      .attr('data-lab-control', 'open')
      .attr('data-lab-item', cat.id)
      .attr('data-cat-id', cat.id)
      .text(cat.name)
      .on('click', () => {
        openCategory(cat.id);
      });
    $catNav.append($btn);

    const $card = $('<div class="dept-card"></div>').append(
      $('<h2></h2>').text(cat.name),
      $('<p></p>').text(DEPT_NOTES[cat.name] || `${cat.name} collection`),
    );
    $deptGrid.append($card);
  }

  const $sortSelect = $('#sortSelect').empty();
  for (const s of sorts) {
    $sortSelect.append($('<option></option>').attr('value', s.id).text(s.label));
  }

  $sortSelect.on('change', () => {
    activeSortId = String($sortSelect.val() || sorts[0].id);
    fetchListing(0, false);
  });

  $('#loadMoreBtn').on('click', () => {
    if (listingHasMore) {
      fetchListing(nextListingOffset, true);
    }
  });

  $('#searchForm').on('submit', (ev) => {
    ev.preventDefault();
    const q = String($('#searchInput').val() || '').trim();
    $('.nav-cat-btn').removeClass('is-active');
    $('#resultsGrid').empty();
    $('#noResultsText').prop('hidden', true);
    showScreen('#scrResults');
    lab.ask<string[]>('search', {q}).then(
      (ids) => {
        const $grid = $('#resultsGrid').empty();
        if (!ids.length) {
          $('#noResultsText').prop('hidden', false);
          return;
        }
        $('#noResultsText').prop('hidden', true);
        for (const pid of ids) {
          const $el = createProductTileElement(pid, false);
          if ($el) $grid.append($el);
        }
      },
      (err: {lab?: string}) => {
        lab.fact('error', err?.lab === 'network' ? 'network' : 'refused');
      },
    );
  });

  $('#addCartBtn').on('click', () => {
    if (!currentProductId || addingToCart) return;
    const p = productById[currentProductId];
    if (!p) return;
    const chosenOption =
      p.options && p.options.length > 0 ? String($('#prodOptionSelect').val() || '') || null : null;

    addingToCart = true;
    $('#addCartBtn').prop('disabled', true).text('Adding');
    $('#addFeedback').removeClass('ok').text('');
    refreshProdStepper();

    lab.records
      .add<CartRecord>('cart', {
        product: p.id,
        option: chosenOption,
        qty: pendingProdQty,
      })
      .then(() => syncFromSite())
      .then(
        () => {
          addingToCart = false;
          $('#addCartBtn').prop('disabled', false).text('Add to cart');
          $('#addFeedback').addClass('ok').text('Added to cart.');
          refreshProdStepper();
        },
        (err: {lab?: string; reason?: string}) => {
          addingToCart = false;
          $('#addCartBtn').prop('disabled', false).text('Add to cart');
          refreshProdStepper();
          if (err?.lab === 'network') {
            lab.fact('error', 'network');
            $('#addFeedback')
              .removeClass('ok')
              .text('We could not confirm that item was added. Check your cart before trying again.');
          } else {
            lab.fact('error', 'refused');
            let msg = 'Could not add item to cart.';
            if (err?.reason === 'choose_option') {
              msg = `Choose a ${p.option_label || 'option'} first.`;
            } else if (err?.reason === 'in_cart') {
              msg = 'That item and option is already in your cart.';
            }
            $('#addFeedback').removeClass('ok').text(msg);
          }
        },
      );
  });

  $('#openCartBtn').on('click', () => {
    $('.nav-cat-btn').removeClass('is-active');
    syncFromSite().then(() => {
      showScreen('#scrCart');
    });
  });

  $('#checkoutBtn').on('click', () => {
    if (siteCartRecords.length > 0) {
      openCheckoutScreen();
    }
  });

  $('#backToCartBtn').on('click', () => {
    showScreen('#scrCart');
  });

  $('#placeOrderBtn').on('click', () => {
    $('#placeOrderBtn').prop('disabled', true).text('Placing order…');
    $('#checkoutError').text('');
    lab.records.add<OrderRecord>('orders', {}).then(
      (order) => {
        $('#placedRef').text(order.ref);
        $('#placedTotal').text(formatDollarsFixed(order.total));
        showScreen('#scrPlaced');
        syncFromSite();
      },
      (err: {lab?: string}) => {
        $('#placeOrderBtn').prop('disabled', false).text('Place order');
        if (err?.lab === 'network') {
          lab.fact('error', 'network');
          $('#checkoutError').text('Connection lost while placing your order. Do not submit again.');
        } else {
          lab.fact('error', 'refused');
          $('#checkoutError').text('Your order could not be placed.');
        }
      },
    );
  });

  syncFromSite();
});
