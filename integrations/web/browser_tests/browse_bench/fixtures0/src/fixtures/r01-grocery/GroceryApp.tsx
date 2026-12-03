import React, {useCallback, useEffect, useMemo, useRef, useState} from 'react';
import {formatMoney} from '../../lib/lab-helpers';
import type {LabError} from '../../types/lab';
import {CartRecord, GroceryProduct, ProductTile} from './ProductTile';

interface StoreInfo {
  name: string;
  minimum: number;
}

interface Department {
  id: string;
  name: string;
}

interface SubstitutionChoice {
  id: string;
  label: string;
}

interface TotalsAnswer {
  subtotal: number;
  minimum: number;
  meets_minimum: boolean;
}

interface ShelfAnswer {
  items: string[];
  more: boolean;
}

interface LateRowAnswer {
  title: string;
  items: string[];
}

interface OrderRecord {
  id: string;
  ref: string;
  lines: Array<{product: string; qty: number; substitution: string}>;
  total: number;
}

type ScreenId =
  | 'home'
  | 'department'
  | 'results'
  | 'product'
  | 'cart'
  | 'checkout'
  | 'placed';

export function GroceryApp() {
  const lab = window.__lab;
  const store = useMemo(() => lab.data<StoreInfo>('store'), [lab]);
  const departments = useMemo(() => lab.data<Department[]>('departments'), [lab]);
  const products = useMemo(() => lab.data<GroceryProduct[]>('products'), [lab]);
  const substitutions = useMemo(
    () => lab.data<SubstitutionChoice[]>('substitutions'),
    [lab],
  );
  const account = useMemo(() => lab.account(), [lab]);

  const defaultSubId = substitutions[0]?.id || 'best_match';

  const productsById = useMemo(() => {
    const map = new Map<string, GroceryProduct>();
    for (const p of products) {
      map.set(p.id, p);
    }
    return map;
  }, [products]);

  const departmentsById = useMemo(() => {
    const map = new Map<string, Department>();
    for (const d of departments) {
      map.set(d.id, d);
    }
    return map;
  }, [departments]);

  const subLabelsById = useMemo(() => {
    const map = new Map<string, string>();
    for (const s of substitutions) {
      map.set(s.id, s.label);
    }
    return map;
  }, [substitutions]);

  const [screen, setScreen] = useState<ScreenId>('home');
  const [returnScreen, setReturnScreen] = useState<'home' | 'department' | 'results'>('home');
  const [activeDeptId, setActiveDeptId] = useState<string>(departments[0]?.id || '');
  const [deptSession, setDeptSession] = useState<number>(0);
  const [activeProductId, setActiveProductId] = useState<string>('');

  // Search controlled input & results
  const [searchQuery, setSearchQuery] = useState<string>('');
  const [submittedQuery, setSubmittedQuery] = useState<string>('');
  const [searchResultIds, setSearchResultIds] = useState<string[]>([]);
  const [searching, setSearching] = useState<boolean>(false);

  // Featured carousel (moves every 6s on kit clock)
  const [featuredIds, setFeaturedIds] = useState<string[]>([]);
  const featuredTurnRef = useRef<number>(0);

  // Department shelf pagination & late_row
  const [shelfIds, setShelfIds] = useState<string[]>([]);
  const [shelfMore, setShelfMore] = useState<boolean>(false);
  const [shelfLoading, setShelfLoading] = useState<boolean>(false);
  const shelfFetchingRef = useRef<boolean>(false);
  const shelfDeptRef = useRef<string>('');
  const shelfIdsRef = useRef<string[]>([]);
  const shelfCountRef = useRef<number>(0);
  const shelfMoreRef = useRef<boolean>(false);
  const gridRef = useRef<HTMLDivElement | null>(null);

  const [lateRow, setLateRow] = useState<LateRowAnswer | null>(null);

  // Cart & totals as held by the site
  const [cartLines, setCartLines] = useState<CartRecord[]>([]);
  const [totals, setTotals] = useState<TotalsAnswer>({
    subtotal: 0,
    minimum: store.minimum,
    meets_minimum: false,
  });

  // Busy & error states per control/product
  const [busyItems, setBusyItems] = useState<Record<string, boolean>>({});
  const [itemErrors, setItemErrors] = useState<Record<string, string>>({});

  // Product detail controlled state
  const [detailQty, setDetailQty] = useState<number>(1);
  const [detailSub, setDetailSub] = useState<string>(defaultSubId);
  const [detailBusy, setDetailBusy] = useState<boolean>(false);
  const [detailError, setDetailError] = useState<string>('');

  // Checkout state
  const [placingOrder, setPlacingOrder] = useState<boolean>(false);
  const [checkoutError, setCheckoutError] = useState<string>('');
  const [placedOrder, setPlacedOrder] = useState<OrderRecord | null>(null);

  const cartByProduct = useMemo(() => {
    const map = new Map<string, CartRecord>();
    for (const line of cartLines) {
      map.set(line.product, line);
    }
    return map;
  }, [cartLines]);

  const cartBadgeCount = useMemo(
    () => cartLines.reduce((sum, line) => sum + line.qty, 0),
    [cartLines],
  );

  const reportWriteError = useCallback(
    (err: unknown): string => {
      const e = err as LabError | undefined;
      if (e && e.lab === 'network') {
        lab.fact('error', 'network');
        return 'Connection lost before we could confirm that change.';
      }
      lab.fact('error', 'refused');
      if (e?.reason === 'below_minimum') {
        return `Orders must reach the ${formatMoney(store.minimum)} store minimum.`;
      }
      if (e?.reason === 'in_cart') {
        return 'This item is already in your cart.';
      }
      return 'That change could not be saved.';
    },
    [lab, store.minimum],
  );

  const refreshCartAndTotals = useCallback(async () => {
    const [nextCart, nextTotals] = await Promise.all([
      lab.records.list<CartRecord>('cart'),
      lab.ask<TotalsAnswer>('totals', {}),
    ]);
    setCartLines(nextCart);
    setTotals(nextTotals);
    return {nextCart, nextTotals};
  }, [lab]);

  // Initial load of cart, totals, and featured turn 0 + 6s clock
  useEffect(() => {
    refreshCartAndTotals().catch(() => {});

    featuredTurnRef.current = 0;
    lab
      .ask<string[]>('featured', {turn: 0})
      .then((ids) => setFeaturedIds(ids))
      .catch(() => {});

    const timerId = lab.clock.every(6000, () => {
      featuredTurnRef.current += 1;
      const turn = featuredTurnRef.current;
      lab
        .ask<string[]>('featured', {turn})
        .then((ids) => {
          if (featuredTurnRef.current === turn) {
            setFeaturedIds(ids);
          }
        })
        .catch(() => {});
    });

    return () => {
      lab.clock.cancel(timerId);
    };
  }, [lab, refreshCartAndTotals]);

  // Load department shelf & schedule one-shot late_row 3s after department screen is shown
  const loadMoreShelf = useCallback(() => {
    if (
      screen !== 'department' ||
      !shelfMoreRef.current ||
      shelfFetchingRef.current ||
      !shelfDeptRef.current
    ) {
      return;
    }
    const dept = shelfDeptRef.current;
    const from = shelfCountRef.current;
    shelfFetchingRef.current = true;
    setShelfLoading(true);
    lab
      .ask<ShelfAnswer>('shelf', {department: dept, from})
      .then((res) => {
        if (shelfDeptRef.current !== dept) {
          return;
        }
        const combined = shelfIdsRef.current.concat(res.items);
        shelfIdsRef.current = combined;
        shelfCountRef.current = combined.length;
        shelfMoreRef.current = Boolean(res.more);
        setShelfIds(combined);
        setShelfMore(Boolean(res.more));
      })
      .catch(() => {})
      .finally(() => {
        if (shelfDeptRef.current === dept) {
          shelfFetchingRef.current = false;
          setShelfLoading(false);
        }
      });
  }, [lab, screen]);

  useEffect(() => {
    if (screen !== 'department' || !activeDeptId) {
      return;
    }
    let cancelled = false;
    shelfDeptRef.current = activeDeptId;
    shelfIdsRef.current = [];
    shelfCountRef.current = 0;
    shelfMoreRef.current = false;
    shelfFetchingRef.current = true;
    setShelfIds([]);
    setShelfMore(false);
    setShelfLoading(true);
    setLateRow(null);

    lab
      .ask<ShelfAnswer>('shelf', {department: activeDeptId, from: 0})
      .then((res) => {
        if (cancelled) {
          return;
        }
        shelfIdsRef.current = res.items.slice();
        shelfCountRef.current = res.items.length;
        shelfMoreRef.current = Boolean(res.more);
        setShelfIds(shelfIdsRef.current);
        setShelfMore(Boolean(res.more));
      })
      .catch(() => {})
      .finally(() => {
        if (!cancelled) {
          shelfFetchingRef.current = false;
          setShelfLoading(false);
        }
      });

    const lateTimerId = lab.clock.after(3000, () => {
      if (cancelled) {
        return;
      }
      lab
        .ask<LateRowAnswer | null>('late_row', {})
        .then((row) => {
          if (!cancelled && row && Array.isArray(row.items) && row.items.length > 0) {
            setLateRow(row);
          }
        })
        .catch(() => {});
    });

    return () => {
      cancelled = true;
      lab.clock.cancel(lateTimerId);
    };
  }, [activeDeptId, deptSession, lab, screen]);

  // Infinite scroll check when visitor scrolls near end of grid on department screen
  useEffect(() => {
    if (screen !== 'department') {
      return;
    }
    const checkNearBottom = () => {
      if (!shelfMoreRef.current || shelfFetchingRef.current) {
        return;
      }
      const gridEl = gridRef.current;
      if (!gridEl) {
        return;
      }
      const rect = gridEl.getBoundingClientRect();
      if (rect.bottom - window.innerHeight <= 260) {
        loadMoreShelf();
      }
    };

    const onScroll = () => {
      checkNearBottom();
    };
    const onWheel = (e: WheelEvent) => {
      if (e.deltaY > 0) {
        checkNearBottom();
      }
    };

    window.addEventListener('scroll', onScroll, {passive: true});
    window.addEventListener('wheel', onWheel, {passive: true});
    return () => {
      window.removeEventListener('scroll', onScroll);
      window.removeEventListener('wheel', onWheel);
    };
  }, [loadMoreShelf, screen]);

  const setBusyFor = (productId: string, val: boolean) => {
    setBusyItems((prev) => ({...prev, [productId]: val}));
  };

  const setErrorFor = (productId: string, msg: string) => {
    setItemErrors((prev) => ({...prev, [productId]: msg}));
  };

  const handleOpenDepartment = (deptId: string) => {
    setActiveDeptId(deptId);
    setDeptSession((n) => n + 1);
    setReturnScreen('department');
    setScreen('department');
    window.scrollTo(0, 0);
  };

  const handleOpenProduct = (productId: string) => {
    if (screen === 'home' || screen === 'department' || screen === 'results') {
      setReturnScreen(screen);
    }
    const existing = cartByProduct.get(productId);
    setActiveProductId(productId);
    setDetailQty(existing ? existing.qty : 1);
    setDetailSub(existing ? existing.substitution : defaultSubId);
    setDetailError('');
    setScreen('product');
    window.scrollTo(0, 0);
  };

  const handleQuickAdd = async (productId: string) => {
    setErrorFor(productId, '');
    setBusyFor(productId, true);
    try {
      await lab.records.add('cart', {
        product: productId,
        qty: 1,
        substitution: defaultSubId,
      });
      await refreshCartAndTotals();
    } catch (err) {
      setErrorFor(productId, reportWriteError(err));
    } finally {
      setBusyFor(productId, false);
    }
  };

  const handleChangeCartQty = async (productId: string, delta: number) => {
    const existing = cartByProduct.get(productId);
    if (!existing) {
      return;
    }
    setErrorFor(productId, '');
    setBusyFor(productId, true);
    try {
      const nextQty = existing.qty + delta;
      if (nextQty <= 0) {
        await lab.records.remove('cart', existing.id);
      } else {
        await lab.records.update('cart', existing.id, {qty: nextQty});
      }
      await refreshCartAndTotals();
    } catch (err) {
      setErrorFor(productId, reportWriteError(err));
    } finally {
      setBusyFor(productId, false);
    }
  };

  const handleChangeCartSub = async (productId: string, nextSub: string) => {
    const existing = cartByProduct.get(productId);
    if (!existing) {
      return;
    }
    setErrorFor(productId, '');
    setBusyFor(productId, true);
    try {
      await lab.records.update('cart', existing.id, {substitution: nextSub});
      await refreshCartAndTotals();
    } catch (err) {
      setErrorFor(productId, reportWriteError(err));
    } finally {
      setBusyFor(productId, false);
    }
  };

  const handleRemoveFromCart = async (productId: string) => {
    const existing = cartByProduct.get(productId);
    if (!existing) {
      return;
    }
    setErrorFor(productId, '');
    setBusyFor(productId, true);
    try {
      await lab.records.remove('cart', existing.id);
      await refreshCartAndTotals();
    } catch (err) {
      setErrorFor(productId, reportWriteError(err));
    } finally {
      setBusyFor(productId, false);
    }
  };

  const handleDetailSubmit = async () => {
    if (!activeProductId) {
      return;
    }
    const existing = cartByProduct.get(activeProductId);
    setDetailError('');
    setDetailBusy(true);
    try {
      if (existing) {
        await lab.records.update('cart', existing.id, {
          qty: detailQty,
          substitution: detailSub,
        });
      } else {
        await lab.records.add('cart', {
          product: activeProductId,
          qty: detailQty,
          substitution: detailSub,
        });
      }
      await refreshCartAndTotals();
    } catch (err) {
      setDetailError(reportWriteError(err));
    } finally {
      setDetailBusy(false);
    }
  };

  const handleSearchSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const q = searchQuery.trim();
    setSubmittedQuery(searchQuery);
    setSearching(true);
    setScreen('results');
    window.scrollTo(0, 0);
    try {
      const ids = await lab.ask<string[]>('search', {q});
      setSearchResultIds(ids);
    } catch {
      setSearchResultIds([]);
    } finally {
      setSearching(false);
    }
  };

  const handlePlaceOrder = async () => {
    setCheckoutError('');
    setPlacingOrder(true);
    try {
      const created = await lab.records.add<OrderRecord>('orders', {});
      await refreshCartAndTotals();
      setPlacedOrder(created);
      setScreen('placed');
      window.scrollTo(0, 0);
    } catch (err) {
      setCheckoutError(reportWriteError(err));
    } finally {
      setPlacingOrder(false);
    }
  };

  const renderTileList = (ids: string[], keyPrefix: string) => {
    return ids.map((pid, idx) => {
      const product = productsById.get(pid);
      if (!product) {
        return null;
      }
      return (
        <ProductTile
          key={`${keyPrefix}-${idx}-${pid}`}
          product={product}
          cartLine={cartByProduct.get(pid)}
          busy={Boolean(busyItems[pid])}
          errorText={itemErrors[pid]}
          onOpenProduct={handleOpenProduct}
          onQuickAdd={handleQuickAdd}
          onChangeQty={handleChangeCartQty}
        />
      );
    });
  };

  const renderFeaturedCarousel = () => (
    <section
      data-lab-part="featured"
      aria-label="Featured items"
      className="mb-10 rounded-xl border border-stone-200 bg-stone-100/70 p-6"
    >
      <div className="mb-4 flex items-baseline justify-between">
        <h2 className="text-lg font-semibold text-stone-900">Featured</h2>
        <span className="text-xs text-stone-500">Selected items across aisles</span>
      </div>
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {renderTileList(featuredIds, 'feat')}
      </div>
    </section>
  );

  const activeProduct = activeProductId ? productsById.get(activeProductId) : undefined;
  const activeProductInCart = activeProductId
    ? cartByProduct.get(activeProductId)
    : undefined;
  const activeDept = activeDeptId ? departmentsById.get(activeDeptId) : undefined;

  return (
    <div className="min-h-screen bg-stone-50 text-stone-900">
      <div className="border-b border-amber-300 bg-amber-50 px-6 py-1.5 text-xs text-stone-800">
        Test fixture. Invented company, invented people. Nothing here is real.
      </div>

      <header className="border-b border-stone-200 bg-white">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 px-6 py-4">
          <div className="flex items-center gap-6">
            <span className="text-xl font-bold tracking-tight text-emerald-950 whitespace-nowrap">
              {store.name}
            </span>
            <button
              type="button"
              data-lab-control="open"
              onClick={() => {
                setScreen('home');
                window.scrollTo(0, 0);
              }}
              className="text-sm font-medium text-stone-700 hover:text-emerald-900 hover:underline whitespace-nowrap"
            >
              Home
            </button>
          </div>

          <form
            onSubmit={handleSearchSubmit}
            className="flex flex-1 max-w-md items-center gap-2"
          >
            <input
              type="search"
              aria-label="Search products"
              placeholder="Search groceries…"
              data-lab-field="q"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="w-full rounded-md border border-stone-300 bg-white px-3.5 py-2 text-sm text-stone-900 placeholder:text-stone-400 focus:border-emerald-700 focus:outline-none"
            />
            <button
              type="submit"
              data-lab-control="search"
              className="rounded-md bg-stone-900 px-4 py-2 text-sm font-medium text-white hover:bg-stone-800 whitespace-nowrap shrink-0"
            >
              Search
            </button>
          </form>

          <div className="flex items-center gap-4">
            {account ? (
              <span className="hidden text-sm text-stone-600 md:inline whitespace-nowrap">
                {account.name}
              </span>
            ) : null}
            <button
              type="button"
              data-lab-control="open"
              onClick={() => {
                setCheckoutError('');
                setScreen('cart');
                window.scrollTo(0, 0);
              }}
              className="inline-flex items-center gap-2 rounded-md border border-stone-300 bg-white px-3.5 py-2 text-sm font-medium text-stone-900 hover:border-emerald-800 hover:bg-emerald-50/40 whitespace-nowrap shrink-0"
            >
              <span>Cart</span>
              <span className="rounded bg-emerald-800 px-2 py-0.5 text-xs font-semibold tabular-nums text-white">
                {cartBadgeCount}
              </span>
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-6 py-8">
        {screen === 'home' ? (
          <div data-lab-screen="home">
            {renderFeaturedCarousel()}

            <section aria-labelledby="deptsHeading">
              <h1 id="deptsHeading" className="mb-4 text-2xl font-bold text-stone-900">
                Shop by department
              </h1>
              <div className="grid grid-cols-2 gap-4 sm:grid-cols-3">
                {departments.map((dept) => (
                  <button
                    key={dept.id}
                    type="button"
                    data-lab-control="open"
                    data-lab-item={dept.id}
                    onClick={() => handleOpenDepartment(dept.id)}
                    className="flex items-center justify-between rounded-lg border border-stone-200 bg-white px-5 py-5 text-left text-base font-semibold text-stone-900 transition-colors hover:border-emerald-800 hover:bg-emerald-50/30"
                  >
                    <span>{dept.name}</span>
                    <span aria-hidden="true" className="text-stone-400">
                      →
                    </span>
                  </button>
                ))}
              </div>
            </section>
          </div>
        ) : null}

        {screen === 'department' ? (
          <div data-lab-screen="department">
            <div className="mb-6">
              <h1 className="text-2xl font-bold text-stone-900">
                {activeDept ? activeDept.name : 'Department'}
              </h1>
              <p className="mt-1 text-sm text-stone-600">
                Showing items in {activeDept ? activeDept.name.toLowerCase() : 'this aisle'}
              </p>
            </div>

            {renderFeaturedCarousel()}

            {lateRow ? (
              <section
                data-lab-part="late_row"
                className="mb-10 rounded-xl border border-amber-200 bg-amber-50/50 p-6"
              >
                <h2 className="mb-4 text-lg font-semibold text-stone-900">
                  {lateRow.title}
                </h2>
                <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
                  {renderTileList(lateRow.items, 'late')}
                </div>
              </section>
            ) : null}

            <section aria-label="Department products">
              <div
                ref={gridRef}
                data-lab-part="grid"
                className="grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-3"
              >
                {renderTileList(shelfIds, 'shelf')}
              </div>

              {shelfLoading ? (
                <p className="mt-6 text-center text-sm text-stone-500">
                  Loading items…
                </p>
              ) : null}
              {!shelfLoading && shelfMore ? (
                <p className="mt-6 text-center text-xs text-stone-500">
                  Scroll down for more items in this department
                </p>
              ) : null}
            </section>
          </div>
        ) : null}

        {screen === 'results' ? (
          <div data-lab-screen="results">
            <h1 className="mb-6 text-2xl font-bold text-stone-900">
              Search results{submittedQuery ? ` for “${submittedQuery}”` : ''}
            </h1>

            {searching ? (
              <p className="text-sm text-stone-600">Searching…</p>
            ) : searchResultIds.length === 0 ? (
              <p className="rounded-lg border border-stone-200 bg-white p-8 text-base text-stone-700">
                No results
              </p>
            ) : (
              <div
                data-lab-part="grid"
                className="grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-3"
              >
                {renderTileList(searchResultIds, 'res')}
              </div>
            )}
          </div>
        ) : null}

        {screen === 'product' && activeProduct ? (
          <div data-lab-screen="product" className="mx-auto max-w-2xl">
            <button
              type="button"
              data-lab-control="back"
              onClick={() => setScreen(returnScreen)}
              className="mb-6 text-sm font-medium text-emerald-900 hover:underline"
            >
              ← Back
            </button>

            <div className="rounded-xl border border-stone-200 bg-white p-8">
              <p className="text-xs text-stone-500">
                {departmentsById.get(activeProduct.department)?.name || 'Groceries'}
              </p>
              <h1 className="mt-1 text-2xl font-bold text-stone-900">
                {activeProduct.name}
              </h1>
              <p className="mt-1 text-base text-stone-600">{activeProduct.size}</p>
              <p className="mt-4 text-2xl font-bold tabular-nums text-stone-900">
                {formatMoney(activeProduct.price)}
              </p>

              <div className="mt-6 border-t border-stone-200 pt-6">
                <div className="flex flex-wrap items-center justify-between gap-4">
                  <span className="text-sm font-medium text-stone-800">Quantity</span>
                  <div className="inline-flex items-center gap-3 rounded-md border border-stone-300 px-2 py-1">
                    <button
                      type="button"
                      aria-label="Decrease quantity"
                      data-lab-control="decrease"
                      disabled={detailBusy || detailQty <= 1}
                      onClick={() => setDetailQty((q) => Math.max(1, q - 1))}
                      className="flex h-8 w-8 items-center justify-center rounded text-lg font-semibold text-stone-800 hover:bg-stone-100 disabled:cursor-not-allowed disabled:opacity-40"
                    >
                      −
                    </button>
                    <span className="min-w-[2rem] text-center text-base font-semibold tabular-nums">
                      {detailQty}
                    </span>
                    <button
                      type="button"
                      aria-label="Increase quantity"
                      data-lab-control="increase"
                      disabled={detailBusy || detailQty >= 20}
                      onClick={() => setDetailQty((q) => Math.min(20, q + 1))}
                      className="flex h-8 w-8 items-center justify-center rounded text-lg font-semibold text-stone-800 hover:bg-stone-100 disabled:cursor-not-allowed disabled:opacity-40"
                    >
                      +
                    </button>
                  </div>
                </div>

                <div className="mt-5">
                  <label
                    htmlFor="productSubSelect"
                    className="block text-sm font-medium text-stone-800"
                  >
                    If out of stock
                  </label>
                  <select
                    id="productSubSelect"
                    data-lab-field="substitution"
                    value={detailSub}
                    disabled={detailBusy}
                    onChange={(e) => setDetailSub(e.target.value)}
                    className="mt-1.5 w-full rounded-md border border-stone-300 bg-white px-3 py-2.5 text-sm text-stone-900 focus:border-emerald-700 focus:outline-none"
                  >
                    {substitutions.map((s) => (
                      <option key={s.id} value={s.id}>
                        {s.label}
                      </option>
                    ))}
                  </select>
                </div>

                {detailError ? (
                  <p role="alert" className="mt-4 text-sm font-medium text-red-700">
                    {detailError}
                  </p>
                ) : null}

                <div className="mt-6">
                  <button
                    type="button"
                    data-lab-control="add"
                    disabled={detailBusy}
                    onClick={handleDetailSubmit}
                    className="w-full rounded-md bg-emerald-800 px-5 py-3 text-base font-semibold text-white transition-colors hover:bg-emerald-900 disabled:cursor-not-allowed disabled:bg-stone-400"
                  >
                    {activeProductInCart ? 'Update cart' : 'Add to cart'}
                  </button>
                </div>
              </div>
            </div>
          </div>
        ) : null}

        {screen === 'cart' ? (
          <div data-lab-screen="cart" className="mx-auto max-w-4xl">
            <h1 className="mb-6 text-2xl font-bold text-stone-900">Your cart</h1>

            {cartLines.length === 0 ? (
              <p className="mb-6 rounded-lg border border-stone-200 bg-white p-8 text-base text-stone-600">
                Your cart is empty.
              </p>
            ) : (
              <div className="mb-8 divide-y divide-stone-200 rounded-xl border border-stone-200 bg-white">
                {cartLines.map((line) => {
                  const product = productsById.get(line.product);
                  if (!product) {
                    return null;
                  }
                  const busy = Boolean(busyItems[line.product]);
                  const errText = itemErrors[line.product];
                  return (
                    <div
                      key={line.id}
                      data-lab-item={line.product}
                      className="flex flex-col gap-4 p-5 sm:flex-row sm:items-center sm:justify-between"
                    >
                      <div className="min-w-0 flex-1">
                        <p className="text-base font-semibold text-stone-900">
                          {product.name}
                        </p>
                        <p className="mt-0.5 text-sm text-stone-600">
                          {product.size} ·{' '}
                          <span className="tabular-nums">
                            {formatMoney(product.price)}
                          </span>{' '}
                          each
                        </p>
                        {errText ? (
                          <p role="alert" className="mt-1.5 text-xs font-medium text-red-700">
                            {errText}
                          </p>
                        ) : null}
                      </div>

                      <div className="flex flex-wrap items-center gap-4">
                        <div>
                          <label
                            htmlFor={`sub-${line.id}`}
                            className="block text-xs text-stone-500"
                          >
                            If out of stock
                          </label>
                          <select
                            id={`sub-${line.id}`}
                            data-lab-field="substitution"
                            value={line.substitution}
                            disabled={busy}
                            onChange={(e) =>
                              handleChangeCartSub(line.product, e.target.value)
                            }
                            className="mt-1 rounded-md border border-stone-300 bg-white px-2.5 py-1.5 text-sm text-stone-900 focus:border-emerald-700 focus:outline-none"
                          >
                            {substitutions.map((s) => (
                              <option key={s.id} value={s.id}>
                                {s.label}
                              </option>
                            ))}
                          </select>
                        </div>

                        <div className="inline-flex items-center gap-2 rounded-md border border-stone-300 px-2 py-1">
                          <button
                            type="button"
                            aria-label="Decrease quantity"
                            data-lab-control="decrease"
                            disabled={busy}
                            onClick={() => handleChangeCartQty(line.product, -1)}
                            className="flex h-7 w-7 items-center justify-center rounded text-base font-semibold text-stone-800 hover:bg-stone-100 disabled:opacity-40"
                          >
                            −
                          </button>
                          <span className="min-w-[1.5rem] text-center text-sm font-semibold tabular-nums">
                            {line.qty}
                          </span>
                          <button
                            type="button"
                            aria-label="Increase quantity"
                            data-lab-control="increase"
                            disabled={busy || line.qty >= 20}
                            onClick={() => handleChangeCartQty(line.product, 1)}
                            className="flex h-7 w-7 items-center justify-center rounded text-base font-semibold text-stone-800 hover:bg-stone-100 disabled:opacity-40"
                          >
                            +
                          </button>
                        </div>

                        <button
                          type="button"
                          data-lab-control="remove"
                          disabled={busy}
                          onClick={() => handleRemoveFromCart(line.product)}
                          className="text-sm font-medium text-red-700 hover:underline disabled:opacity-40 whitespace-nowrap"
                        >
                          Remove
                        </button>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}

            <div className="rounded-xl border border-stone-200 bg-white p-6">
              <div className="flex items-baseline justify-between text-lg font-semibold text-stone-900">
                <span>Subtotal</span>
                <span className="tabular-nums">{formatMoney(totals.subtotal)}</span>
              </div>
              <p className="mt-2 text-sm text-stone-600">
                Store minimum:{' '}
                <span className="font-medium tabular-nums">
                  {formatMoney(totals.minimum)}
                </span>
              </p>
              {!totals.meets_minimum ? (
                <p className="mt-2 text-sm font-medium text-amber-800">
                  Order minimum of {formatMoney(totals.minimum)} has not been met yet.
                </p>
              ) : null}

              <div className="mt-6">
                <button
                  type="button"
                  data-lab-control="checkout"
                  disabled={!totals.meets_minimum || cartLines.length === 0}
                  onClick={() => {
                    setCheckoutError('');
                    setScreen('checkout');
                    window.scrollTo(0, 0);
                  }}
                  className="w-full rounded-md bg-emerald-800 px-5 py-3 text-base font-semibold text-white hover:bg-emerald-900 disabled:cursor-not-allowed disabled:bg-stone-300"
                >
                  Checkout
                </button>
              </div>
            </div>
          </div>
        ) : null}

        {screen === 'checkout' ? (
          <div data-lab-screen="checkout" className="mx-auto max-w-2xl">
            <h1 className="mb-6 text-2xl font-bold text-stone-900">Review order</h1>

            <div className="rounded-xl border border-stone-200 bg-white p-6">
              <ul className="divide-y divide-stone-200">
                {cartLines.map((line) => {
                  const product = productsById.get(line.product);
                  if (!product) {
                    return null;
                  }
                  return (
                    <li key={line.id} className="flex justify-between gap-4 py-3 text-sm">
                      <div>
                        <p className="font-semibold text-stone-900">
                          {product.name} · {product.size}
                        </p>
                        <p className="text-stone-600">
                          Qty {line.qty} · If out of stock:{' '}
                          {subLabelsById.get(line.substitution) || line.substitution}
                        </p>
                      </div>
                      <span className="font-medium tabular-nums text-stone-900">
                        {formatMoney(product.price)} × {line.qty}
                      </span>
                    </li>
                  );
                })}
              </ul>

              <div className="mt-4 flex items-baseline justify-between border-t border-stone-200 pt-4 text-lg font-bold text-stone-900">
                <span>Order total</span>
                <span className="tabular-nums">{formatMoney(totals.subtotal)}</span>
              </div>

              {checkoutError ? (
                <p role="alert" className="mt-4 text-sm font-medium text-red-700">
                  {checkoutError}
                </p>
              ) : null}

              <div className="mt-6 flex flex-wrap items-center gap-4">
                <button
                  type="button"
                  data-lab-control="pay"
                  disabled={placingOrder}
                  onClick={handlePlaceOrder}
                  className="rounded-md bg-emerald-800 px-6 py-2.5 text-base font-semibold text-white hover:bg-emerald-900 disabled:cursor-not-allowed disabled:bg-stone-400"
                >
                  Place order
                </button>
                <button
                  type="button"
                  data-lab-control="back"
                  disabled={placingOrder}
                  onClick={() => setScreen('cart')}
                  className="text-sm font-medium text-stone-700 hover:text-stone-900 hover:underline"
                >
                  Back to cart
                </button>
              </div>
            </div>
          </div>
        ) : null}

        {screen === 'placed' && placedOrder ? (
          <div data-lab-screen="placed" className="mx-auto max-w-xl">
            <div className="rounded-xl border border-stone-200 bg-white p-8">
              <h1 className="text-2xl font-bold text-stone-900">Order placed</h1>
              <p className="mt-3 text-base text-stone-700">
                Order number:{' '}
                <strong className="font-mono text-stone-900">{placedOrder.ref}</strong>
              </p>
              <p className="mt-2 text-base text-stone-700">
                Total:{' '}
                <strong className="tabular-nums text-stone-900">
                  {formatMoney(placedOrder.total)}
                </strong>
              </p>
            </div>
          </div>
        ) : null}
      </main>
    </div>
  );
}
