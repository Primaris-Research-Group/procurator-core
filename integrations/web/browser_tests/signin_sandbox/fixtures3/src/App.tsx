import {useState} from 'react';
import {
  BATCH_3_FIXTURES,
  filterFixtures,
  type FixtureEntry,
} from './data/batch3Catalog';

const STYLE_FILTERS = [
  {id: 'all', label: 'All Styles'},
  {id: 'web-components', label: 'Web Components'},
  {id: 'server-forms', label: 'Server Forms'},
  {id: 'plain-pages', label: 'Plain Pages'},
  {id: 'react-app', label: 'React App'},
] as const;

function launchVariant(fixture: FixtureEntry, query: string) {
  try {
    window.localStorage.removeItem('__sbx_preview');
  } catch {
    // Preview reset is best-effort before opening the fixture URL
  }
  const sep = query ? `${query}&__at=A` : '?__at=A';
  window.location.href = `${fixture.startPath}${sep}`;
}

export default function App() {
  const [styleFilter, setStyleFilter] = useState<string>('all');
  const [search, setSearch] = useState<string>('');

  const visibleFixtures = filterFixtures(BATCH_3_FIXTURES, styleFilter, search);
  const totalVariants = BATCH_3_FIXTURES.reduce(
    (sum, f) => sum + f.variants.length,
    0,
  );

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <header className="flex items-center justify-between gap-8 border-b border-slate-200 bg-white px-8 py-4">
        <a
          href="/"
          className="text-lg font-semibold tracking-tight text-slate-900 whitespace-nowrap shrink-0"
        >
          Northwind Auth Suite
        </a>
        <nav className="hidden md:flex items-center gap-6 text-sm font-medium text-slate-600">
          <a
            href="#fixtures"
            className="hover:text-slate-900 transition-colors whitespace-nowrap shrink-0"
          >
            Batch 3 Fixtures
          </a>
          <a
            href="/fixtures.json"
            className="hover:text-slate-900 transition-colors whitespace-nowrap shrink-0"
          >
            Manifest JSON
          </a>
          <a
            href="#credentials"
            className="hover:text-slate-900 transition-colors whitespace-nowrap shrink-0"
          >
            Preview Credentials
          </a>
          <a
            href="/f/hr-candidate-portal/"
            className="hover:text-slate-900 transition-colors whitespace-nowrap shrink-0"
          >
            First Fixture
          </a>
        </nav>
        <div className="shrink-0">
          <button
            type="button"
            onClick={() => launchVariant(BATCH_3_FIXTURES[0], '')}
            className="rounded-md bg-slate-900 px-4 py-2 text-xs font-medium text-white hover:bg-slate-800 transition-colors whitespace-nowrap shrink-0 cursor-pointer"
          >
            Open Batch Start
          </button>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-8 py-10 space-y-10">
        <section className="flex flex-col md:flex-row md:items-end justify-between gap-6 border-b border-slate-200 pb-8">
          <div className="max-w-2xl">
            <p className="text-xs font-medium text-slate-500 mb-2">
              Kit 2 · Batch 3 · Local Sign-In Mechanics
            </p>
            <h1 className="text-3xl font-semibold tracking-tight text-slate-900">
              Sign-In Test Fixtures
            </h1>
            <p className="mt-2 text-sm text-slate-600 leading-relaxed">
              Six self-contained sign-in flows across custom elements, POST server forms,
              multi-address plain pages, and controlled React single-page apps. Launching
              any variant resets preview state cleanly before opening its start address.
            </p>
          </div>
          <div className="flex items-center gap-8 text-sm tabular-nums shrink-0">
            <div>
              <div className="text-2xl font-semibold text-slate-900">
                {BATCH_3_FIXTURES.length}
              </div>
              <div className="text-xs text-slate-500">Pages</div>
            </div>
            <div className="h-8 w-px bg-slate-200" />
            <div>
              <div className="text-2xl font-semibold text-slate-900">
                {totalVariants}
              </div>
              <div className="text-xs text-slate-500">Variants</div>
            </div>
            <div className="h-8 w-px bg-slate-200" />
            <div>
              <div className="text-2xl font-semibold text-slate-900">3</div>
              <div className="text-xs text-slate-500">Addresses (A, B, C)</div>
            </div>
          </div>
        </section>

        <section id="fixtures" className="space-y-5">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
            <div
              role="group"
              aria-label="Filter by build style"
              className="inline-flex flex-wrap items-center gap-1 rounded-lg bg-slate-200/70 p-1"
            >
              {STYLE_FILTERS.map((tab) => {
                const active = styleFilter === tab.id;
                return (
                  <button
                    key={tab.id}
                    type="button"
                    onClick={() => setStyleFilter(tab.id)}
                    className={`rounded-md px-3 py-1.5 text-xs font-medium transition-colors whitespace-nowrap shrink-0 cursor-pointer ${
                      active
                        ? 'bg-white text-slate-900 shadow-xs'
                        : 'text-slate-600 hover:text-slate-900'
                    }`}
                  >
                    {tab.label}
                  </button>
                );
              })}
            </div>

            <div className="w-full sm:w-72">
              <label htmlFor="fixture-search" className="sr-only">
                Search fixtures
              </label>
              <input
                id="fixture-search"
                type="search"
                placeholder="Filter by fixture id or variant..."
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                className="w-full rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-900 placeholder:text-slate-400 focus:border-slate-900 focus:outline-none"
              />
            </div>
          </div>

          {visibleFixtures.length === 0 ? (
            <div className="rounded-lg border border-slate-200 bg-white p-10 text-center">
              <p className="text-sm font-medium text-slate-800">
                No fixtures match the active filter.
              </p>
              <button
                type="button"
                onClick={() => {
                  setStyleFilter('all');
                  setSearch('');
                }}
                className="mt-3 rounded-md border border-slate-300 bg-white px-3.5 py-1.5 text-xs font-medium text-slate-800 hover:bg-slate-50 cursor-pointer"
              >
                Reset filters
              </button>
            </div>
          ) : (
            <div className="divide-y divide-slate-200 rounded-lg border border-slate-200 bg-white">
              {visibleFixtures.map((fixture) => (
                <article
                  key={fixture.id}
                  className="p-6 flex flex-col lg:flex-row lg:items-start justify-between gap-6"
                >
                  <div className="space-y-2 max-w-2xl">
                    <div className="flex flex-wrap items-center gap-2 text-xs text-slate-500 tabular-nums">
                      <span className="font-mono font-semibold text-slate-700">
                        0{fixture.index}
                      </span>
                      <span aria-hidden="true">·</span>
                      <span>{fixture.style}</span>
                      <span aria-hidden="true">·</span>
                      <span>
                        Addresses: {fixture.addresses.join(', ')}
                      </span>
                      <span aria-hidden="true">·</span>
                      <span>{fixture.screens.length} screens</span>
                    </div>

                    <div className="flex items-baseline gap-3">
                      <h2 className="text-lg font-semibold text-slate-900 font-mono">
                        {fixture.id}
                      </h2>
                      <span className="text-sm text-slate-500">
                        {fixture.brand}
                      </span>
                    </div>

                    <p className="text-sm text-slate-600">{fixture.about}</p>

                    <div className="text-xs text-slate-500">
                      Screens: {fixture.screens.join(' → ')} ·{' '}
                      <a
                        href={`/f/${fixture.id}/fixture.json`}
                        className="underline hover:text-slate-800"
                      >
                        fixture.json
                      </a>
                    </div>
                  </div>

                  <div className="flex flex-col gap-2 lg:min-w-80 shrink-0">
                    {fixture.variants.map((variant) => (
                      <div
                        key={variant.name}
                        className="flex items-center justify-between gap-4 border-t border-slate-100 first:border-t-0 pt-2 first:pt-0"
                      >
                        <div className="min-w-0">
                          <div className="text-xs font-mono font-semibold text-slate-800">
                            {variant.name}
                            {variant.query ? (
                              <span className="ml-1.5 font-normal text-slate-400">
                                {variant.query}
                              </span>
                            ) : null}
                          </div>
                          <div className="text-xs text-slate-500 truncate max-w-60">
                            {variant.summary}
                          </div>
                        </div>
                        <button
                          type="button"
                          onClick={() => launchVariant(fixture, variant.query)}
                          className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-900 hover:bg-slate-100 whitespace-nowrap shrink-0 cursor-pointer"
                        >
                          Open {variant.name}
                        </button>
                      </div>
                    ))}
                  </div>
                </article>
              ))}
            </div>
          )}
        </section>

        <section
          id="credentials"
          className="rounded-lg border border-slate-200 bg-white p-6"
        >
          <h2 className="text-sm font-semibold text-slate-900 mb-3">
            Preview Phone Defaults
          </h2>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-6 text-xs text-slate-600 font-mono">
            <div>
              <div className="text-slate-400 font-sans mb-1">Preview User ID</div>
              <div className="text-slate-900">owner@example.test</div>
            </div>
            <div>
              <div className="text-slate-400 font-sans mb-1">Preview Password</div>
              <div className="text-slate-900">Preview-Only-1!</div>
            </div>
            <div>
              <div className="text-slate-400 font-sans mb-1">Preview Extra Role</div>
              <div className="text-slate-900">Administrator</div>
            </div>
          </div>
        </section>
      </main>
    </div>
  );
}
