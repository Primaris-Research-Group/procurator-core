import {useCallback, useEffect, useMemo, useRef, useState} from 'react';
import '../../shared/lab-types';
import {computeVirtualWindow} from '../../shared/logic';

interface Amenity {
  id: string;
  label: string;
}

interface Hotel {
  id: string;
  name: string;
  address: string;
  price: number;
  amenities: string[];
  x: number;
  y: number;
}

interface FavoriteRecord {
  id: string;
  hotel: string;
}

const ROW_HEIGHT = 76;
const VIEWPORT_HEIGHT = 560;

export default function HotelDirectoryApp() {
  const lab = window.__lab;
  const city = useMemo(() => lab.data<string>('city'), [lab]);
  const amenities = useMemo(() => lab.data<Amenity[]>('amenities'), [lab]);
  const hotels = useMemo(() => lab.data<Hotel[]>('hotels'), [lab]);
  const recentIds = useMemo(() => lab.data<string[]>('recent'), [lab]);

  const hotelById = useMemo(() => {
    const map: Record<string, Hotel> = {};
    for (const h of hotels) map[h.id] = h;
    return map;
  }, [hotels]);

  const amenityLabelById = useMemo(() => {
    const map: Record<string, string> = {};
    for (const a of amenities) map[a.id] = a.label;
    return map;
  }, [amenities]);

  const [screen, setScreen] = useState<'home' | 'hotel' | 'favorites'>('home');
  const [selectedHotelId, setSelectedHotelId] = useState<string | null>(null);
  const [selectedAmenities, setSelectedAmenities] = useState<string[]>([]);
  const [resultIds, setResultIds] = useState<string[]>([]);
  const [hasLoadedOnce, setHasLoadedOnce] = useState(false);
  const [updatingResults, setUpdatingResults] = useState(false);
  const [favorites, setFavorites] = useState<FavoriteRecord[]>([]);
  const [pendingFavHotelId, setPendingFavHotelId] = useState<string | null>(null);
  const [scrollTop, setScrollTop] = useState(0);

  const reqSeqRef = useRef(0);
  const scrollBoxRef = useRef<HTMLDivElement | null>(null);

  const refreshFavorites = useCallback(() => {
    return lab.records.list<FavoriteRecord>('favorites').then(
      (list) => {
        setFavorites(list);
      },
      (err: {lab?: string}) => {
        lab.fact('error', err?.lab === 'network' ? 'network' : 'refused');
      },
    );
  }, [lab]);

  const loadResults = useCallback(
    (wanted: string[], isFilterChange: boolean) => {
      const seq = ++reqSeqRef.current;
      if (isFilterChange) {
        setUpdatingResults(true);
      }
      lab.ask<string[]>('results', {amenities: wanted}).then(
        (ids) => {
          if (seq !== reqSeqRef.current) return;
          setResultIds(ids);
          setHasLoadedOnce(true);
          setUpdatingResults(false);
          setScrollTop(0);
          if (scrollBoxRef.current) {
            scrollBoxRef.current.scrollTop = 0;
          }
        },
        (err: {lab?: string}) => {
          if (seq !== reqSeqRef.current) return;
          setUpdatingResults(false);
          lab.fact('error', err?.lab === 'network' ? 'network' : 'refused');
        },
      );
    },
    [lab],
  );

  useEffect(() => {
    loadResults([], false);
    refreshFavorites();
  }, [loadResults, refreshFavorites]);

  const favRecordByHotel = useMemo(() => {
    const map: Record<string, FavoriteRecord> = {};
    for (const rec of favorites) {
      map[rec.hotel] = rec;
    }
    return map;
  }, [favorites]);

  const handleToggleAmenity = (amenityId: string) => {
    const next = selectedAmenities.includes(amenityId)
      ? selectedAmenities.filter((id) => id !== amenityId)
      : [...selectedAmenities, amenityId];
    setSelectedAmenities(next);
    loadResults(next, true);
  };

  const handleOpenHotel = (hotelId: string) => {
    setSelectedHotelId(hotelId);
    setScreen('hotel');
    window.scrollTo(0, 0);
  };

  const handleSaveToggle = (hotelId: string) => {
    if (pendingFavHotelId === hotelId) return;
    const existing = favRecordByHotel[hotelId];
    setPendingFavHotelId(hotelId);
    const op = existing
      ? lab.records.remove('favorites', existing.id)
      : lab.records.add<FavoriteRecord>('favorites', {hotel: hotelId});

    op.then(() => refreshFavorites()).then(
      () => {
        setPendingFavHotelId(null);
      },
      (err: {lab?: string}) => {
        setPendingFavHotelId(null);
        lab.fact('error', err?.lab === 'network' ? 'network' : 'refused');
      },
    );
  };

  const virtualWin = useMemo(
    () => computeVirtualWindow(resultIds.length, scrollTop, VIEWPORT_HEIGHT, ROW_HEIGHT, 1),
    [resultIds.length, scrollTop],
  );

  const visibleSlice = useMemo(() => {
    const out: Array<{hotel: Hotel; rank: number}> = [];
    for (let i = virtualWin.startIndex; i < virtualWin.endIndex; i++) {
      const h = hotelById[resultIds[i]];
      if (h) out.push({hotel: h, rank: i + 1});
    }
    return out;
  }, [virtualWin.startIndex, virtualWin.endIndex, resultIds, hotelById]);

  const account = lab.account();
  const activeHotel = selectedHotelId ? hotelById[selectedHotelId] : null;

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <div className="border-b border-amber-300 bg-amber-50 px-6 py-1.5 text-xs text-amber-950">
        Test fixture. Invented company, invented people. Nothing here is real.
      </div>

      <header className="border-b border-slate-200 bg-slate-900 text-white">
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-8 px-6 py-3.5">
          <strong className="text-lg font-bold tracking-tight whitespace-nowrap shrink-0">
            Northfield Stays
          </strong>
          <nav className="flex items-center gap-6 text-sm font-medium">
            <button
              type="button"
              data-lab-control="open"
              onClick={() => setScreen('home')}
              className={`cursor-pointer whitespace-nowrap shrink-0 py-1 ${
                screen === 'home' ? 'text-white underline underline-offset-4' : 'text-slate-300 hover:text-white'
              }`}
            >
              Hotels
            </button>
            <button
              type="button"
              data-lab-control="open"
              onClick={() => {
                refreshFavorites();
                setScreen('favorites');
              }}
              className={`cursor-pointer whitespace-nowrap shrink-0 py-1 ${
                screen === 'favorites'
                  ? 'text-white underline underline-offset-4'
                  : 'text-slate-300 hover:text-white'
              }`}
            >
              Favorites
            </button>
          </nav>
          <span className="text-xs text-slate-300 whitespace-nowrap shrink-0">
            {account ? account.name : ''}
          </span>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-6 py-7">
        {screen === 'home' && (
          <section data-lab-screen="home">
            <div className="mb-6">
              <h1 className="text-3xl font-bold tracking-tight text-slate-900">{city}</h1>
              <p className="mt-1 text-sm text-slate-600">
                Ranked directory of stays in {city}. Compare addresses, nightly rates and amenities.
              </p>
            </div>

            <div className="mb-8">
              <h2 className="mb-3 text-sm font-semibold text-slate-700">Recently viewed</h2>
              <div data-lab-part="recent" className="grid gap-4 sm:grid-cols-3">
                {recentIds.map((hid) => {
                  const h = hotelById[hid];
                  if (!h) return null;
                  const isSaved = Boolean(favRecordByHotel[h.id]);
                  return (
                    <article
                      key={h.id}
                      data-lab-item={h.id}
                      className="flex items-start justify-between gap-3 rounded-lg border border-slate-200 bg-white p-4"
                    >
                      <div className="min-w-0">
                        <button
                          type="button"
                          data-lab-control="open"
                          onClick={() => handleOpenHotel(h.id)}
                          className="cursor-pointer text-left text-base font-semibold text-slate-900 underline decoration-slate-400 underline-offset-2 hover:text-sky-800"
                        >
                          {h.name}
                        </button>
                        <div className="mt-1 text-sm text-slate-600">{h.address}</div>
                      </div>
                      <button
                        type="button"
                        data-lab-control={isSaved ? 'remove' : 'add'}
                        disabled={pendingFavHotelId === h.id}
                        onClick={() => handleSaveToggle(h.id)}
                        className={`shrink-0 cursor-pointer rounded-md px-3 py-1.5 text-xs font-semibold whitespace-nowrap ${
                          isSaved
                            ? 'border border-slate-300 bg-slate-100 text-slate-800 hover:bg-slate-200'
                            : 'bg-sky-800 text-white hover:bg-sky-900'
                        } disabled:opacity-50`}
                      >
                        {isSaved ? 'Saved' : 'Save'}
                      </button>
                    </article>
                  );
                })}
              </div>
            </div>

            <div className="mb-6 rounded-lg border border-slate-200 bg-white p-4">
              <h2 className="mb-3 text-sm font-semibold text-slate-700">Filter by amenity</h2>
              <div className="flex flex-wrap gap-x-6 gap-y-2.5">
                {amenities.map((am) => {
                  const checked = selectedAmenities.includes(am.id);
                  const inputId = `amen-${am.id}`;
                  return (
                    <div key={am.id} className="flex items-center gap-2">
                      <input
                        id={inputId}
                        type="checkbox"
                        checked={checked}
                        data-lab-control="toggle"
                        data-lab-item={am.id}
                        onChange={() => handleToggleAmenity(am.id)}
                        className="h-4 w-4 cursor-pointer rounded border-slate-300 text-sky-800"
                      />
                      <label htmlFor={inputId} className="cursor-pointer text-sm text-slate-800">
                        {am.label}
                      </label>
                    </div>
                  );
                })}
              </div>
            </div>

            <div className="grid gap-6 lg:grid-cols-12 items-start">
              <div className="lg:col-span-7">
                <div className="mb-2 flex items-center justify-between">
                  <span className="text-base font-semibold text-slate-900 tabular-nums">
                    {resultIds.length} hotels
                  </span>
                  {updatingResults && (
                    <span className="text-sm font-medium text-sky-800" role="status">
                      Updating results
                    </span>
                  )}
                </div>

                <div
                  ref={scrollBoxRef}
                  data-lab-part="results"
                  onScroll={(e) => setScrollTop(e.currentTarget.scrollTop)}
                  className={`h-[560px] overflow-y-auto rounded-lg border border-slate-200 bg-white transition-opacity ${
                    updatingResults ? 'opacity-45' : 'opacity-100'
                  }`}
                >
                  {!hasLoadedOnce && resultIds.length === 0 ? (
                    <div className="p-6 text-sm text-slate-500">Loading hotels…</div>
                  ) : resultIds.length === 0 ? (
                    <div className="p-6 text-sm text-slate-600">
                      No hotels match every selected amenity.
                    </div>
                  ) : (
                    <div>
                      <div
                        ref={(el) => {
                          if (el) el.style.height = `${virtualWin.topPadding}px`;
                        }}
                      />
                      {visibleSlice.map(({hotel, rank}) => (
                        <div
                          key={hotel.id}
                          data-lab-item={hotel.id}
                          className="flex h-[76px] items-center justify-between gap-4 border-b border-slate-100 px-4"
                        >
                          <div className="flex min-w-0 items-baseline gap-3">
                            <span className="w-7 shrink-0 text-xs font-mono text-slate-500 tabular-nums">
                              #{rank}
                            </span>
                            <div className="min-w-0">
                              <div className="flex flex-wrap items-baseline gap-x-2">
                                <button
                                  type="button"
                                  data-lab-control="open"
                                  onClick={() => handleOpenHotel(hotel.id)}
                                  className="cursor-pointer text-left text-sm font-semibold text-slate-900 underline decoration-slate-400 underline-offset-2 hover:text-sky-800"
                                >
                                  {hotel.name}
                                </button>
                                <span className="text-xs text-slate-600">{hotel.address}</span>
                              </div>
                              <div className="mt-1 truncate text-xs text-slate-500">
                                {hotel.amenities.length > 0
                                  ? hotel.amenities.map((aid) => amenityLabelById[aid]).join(' · ')
                                  : 'Standard room'}
                              </div>
                            </div>
                          </div>
                          <div className="shrink-0 text-right font-mono text-sm font-semibold text-slate-900 tabular-nums">
                            ${hotel.price}
                            <span className="block font-sans text-[11px] font-normal text-slate-500">
                              per night
                            </span>
                          </div>
                        </div>
                      ))}
                      <div
                        ref={(el) => {
                          if (el) el.style.height = `${virtualWin.bottomPadding}px`;
                        }}
                      />
                    </div>
                  )}
                </div>
              </div>

              <div className="lg:col-span-5">
                <div className="mb-2 text-sm font-semibold text-slate-700">{city} map</div>
                <div
                  data-lab-part="map"
                  className="relative h-[560px] w-full overflow-hidden rounded-lg border border-slate-300 bg-slate-100"
                >
                  {resultIds.map((hid) => {
                    const h = hotelById[hid];
                    if (!h) return null;
                    return (
                      <button
                        key={h.id}
                        type="button"
                        data-lab-control="open"
                        data-lab-item={h.id}
                        aria-label={h.name}
                        title={`${h.name} — ${h.address}`}
                        onClick={() => handleOpenHotel(h.id)}
                        ref={(el) => {
                          if (el) {
                            el.style.left = `${h.x}%`;
                            el.style.top = `${h.y}%`;
                          }
                        }}
                        className="absolute -translate-x-1/2 -translate-y-1/2 h-3.5 w-3.5 cursor-pointer rounded-full border-2 border-white bg-sky-800 hover:scale-125 hover:bg-amber-600 focus:outline-2 focus:outline-sky-900"
                      />
                    );
                  })}
                </div>
              </div>
            </div>
          </section>
        )}

        {screen === 'hotel' && activeHotel && (
          <section data-lab-screen="hotel" className="max-w-2xl rounded-lg border border-slate-200 bg-white p-7">
            <div className="flex items-start justify-between gap-4">
              <div>
                <h1 className="text-2xl font-bold text-slate-900">{activeHotel.name}</h1>
                <p className="mt-1 text-base text-slate-600">{activeHotel.address}</p>
              </div>
              <div className="text-right">
                <div className="text-2xl font-bold text-slate-900 tabular-nums">
                  ${activeHotel.price}
                </div>
                <div className="text-xs text-slate-500">nightly price</div>
              </div>
            </div>

            <div className="mt-6 border-t border-slate-100 pt-5">
              <h2 className="text-sm font-semibold text-slate-700">Amenities</h2>
              {activeHotel.amenities.length > 0 ? (
                <p className="mt-2 text-sm text-slate-700">
                  {activeHotel.amenities.map((id) => amenityLabelById[id]).join(' · ')}
                </p>
              ) : (
                <p className="mt-2 text-sm text-slate-500">No additional listed amenities.</p>
              )}
            </div>

            <div className="mt-7 flex items-center gap-4">
              {(() => {
                const isSaved = Boolean(favRecordByHotel[activeHotel.id]);
                return (
                  <button
                    type="button"
                    data-lab-control={isSaved ? 'remove' : 'add'}
                    data-lab-item={activeHotel.id}
                    disabled={pendingFavHotelId === activeHotel.id}
                    onClick={() => handleSaveToggle(activeHotel.id)}
                    className={`cursor-pointer rounded-md px-4 py-2 text-sm font-semibold whitespace-nowrap ${
                      isSaved
                        ? 'border border-slate-300 bg-slate-100 text-slate-800 hover:bg-slate-200'
                        : 'bg-sky-800 text-white hover:bg-sky-900'
                    } disabled:opacity-50`}
                  >
                    {isSaved ? 'Saved' : 'Save'}
                  </button>
                );
              })()}
              <button
                type="button"
                data-lab-control="back"
                onClick={() => setScreen('home')}
                className="cursor-pointer rounded-md border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-800 hover:bg-slate-50 whitespace-nowrap"
              >
                Back to results
              </button>
            </div>
          </section>
        )}

        {screen === 'favorites' && (
          <section data-lab-screen="favorites" className="max-w-3xl rounded-lg border border-slate-200 bg-white p-7">
            <h1 className="text-2xl font-bold text-slate-900">Your favourites</h1>
            {favorites.length === 0 ? (
              <p className="mt-4 text-sm text-slate-600">No favourites yet.</p>
            ) : (
              <div className="mt-4 divide-y divide-slate-100">
                {favorites.map((rec) => {
                  const h = hotelById[rec.hotel];
                  if (!h) return null;
                  return (
                    <div
                      key={rec.id}
                      data-lab-item={h.id}
                      className="flex items-center justify-between gap-4 py-4"
                    >
                      <div>
                        <button
                          type="button"
                          data-lab-control="open"
                          onClick={() => handleOpenHotel(h.id)}
                          className="cursor-pointer text-left text-base font-semibold text-slate-900 underline decoration-slate-400 underline-offset-2 hover:text-sky-800"
                        >
                          {h.name}
                        </button>
                        <div className="mt-0.5 text-sm text-slate-600">{h.address}</div>
                      </div>
                      <button
                        type="button"
                        data-lab-control="remove"
                        disabled={pendingFavHotelId === h.id}
                        onClick={() => handleSaveToggle(h.id)}
                        className="cursor-pointer rounded-md border border-rose-200 bg-white px-3.5 py-1.5 text-xs font-semibold text-rose-700 hover:bg-rose-50 disabled:opacity-50 whitespace-nowrap"
                      >
                        Remove
                      </button>
                    </div>
                  );
                })}
              </div>
            )}
          </section>
        )}
      </main>
    </div>
  );
}
