import React, { useMemo, useState } from 'react';

interface VariantEntry {
  key: string;
  description: string;
  query: string;
}

interface FixtureEntry {
  index: string;
  id: string;
  siteName: string;
  style: string;
  addresses: string[];
  summary: string;
  variants: VariantEntry[];
}

const BATCH_6_CATALOG: readonly FixtureEntry[] = [
  {
    index: '01',
    id: 'check-box-gate',
    siteName: 'Northwind Workspace',
    style: 'plain-pages',
    addresses: ['A', 'E'],
    summary: 'Sign-in whose Log in button waits for an "I am human" tick box stand-in.',
    variants: [
      { key: 'default', description: 'Check in its own frame on the same address', query: '?frame=same' },
      { key: 'other-address', description: 'Check in a frame on address E', query: '?frame=other' },
      { key: 'in-page', description: 'Check drawn directly in the page', query: '?frame=none' },
      { key: 'passes-itself', description: 'Check passes automatically after 2 s', query: '?frame=same&auto=1' },
    ],
  },
  {
    index: '02',
    id: 'check-image-grid',
    siteName: 'Fabrikam Studio',
    style: 'react-app',
    addresses: ['A', 'E'],
    summary: 'Sign-in followed by a nine-tile bicycle selection puzzle.',
    variants: [
      { key: 'default', description: 'Puzzle in a dialog over the form', query: '' },
      { key: 'whole-page', description: 'Puzzle takes the whole page', query: '?where=page' },
      { key: 'in-frame', description: 'Dialog holds a frame on address E', query: '?where=frame' },
    ],
  },
  {
    index: '03',
    id: 'check-slider',
    siteName: 'Tailspin Market',
    style: 'vue-app',
    addresses: ['A'],
    summary: 'Shop sign-in bringing up a slide-the-piece puzzle after Log in or before the form.',
    variants: [
      { key: 'default', description: 'After Log in, in a dialog over the form', query: '' },
      { key: 'before-form', description: 'Shown on a page of its own before the form', query: '?when=before' },
    ],
  },
  {
    index: '04',
    id: 'check-game',
    siteName: 'Woodgrove Arcade',
    style: 'web-components',
    addresses: ['A', 'E'],
    summary: 'Game account sign-in answered by a three-round orientation game in a frame on address E.',
    variants: [
      { key: 'default', description: 'Three sequential orientation rounds', query: '' },
    ],
  },
  {
    index: '05',
    id: 'check-silent',
    siteName: 'Larkspur Voyages',
    style: 'server-forms',
    addresses: ['A'],
    summary: 'Travel site that scores tries in the background and refuses without stating a reason.',
    variants: [
      { key: 'default', description: 'Message with no reason, once', query: '?how=message' },
      { key: 'empty-form', description: 'Form reloads empty with no message, once', query: '?how=empty' },
      { key: 'refusal-page', description: 'Refusal page with reference code, once', query: '?how=page' },
      { key: 'always', description: 'Every right try is refused', query: '?how=always' },
    ],
  },
  {
    index: '06',
    id: 'check-wait-page',
    siteName: 'Contoso Archive',
    style: 'jquery-page',
    addresses: ['A'],
    summary: 'Site behind a "Checking your browser" page before or after Sign in.',
    variants: [
      { key: 'default', description: 'Before the form; lets visitor through after 3 s', query: '?pass=auto' },
      { key: 'tick', description: 'Before the form; shows a tick box after 3 s', query: '?pass=click' },
      { key: 'never', description: 'Before the form; never lets visitor through', query: '?pass=never' },
      { key: 'after-sign-in', description: 'After Sign in; lets visitor through after 3 s', query: '?pass=auto&when=after' },
    ],
  },
];

export default function App() {
  const [styleFilter, setStyleFilter] = useState<string>('all');
  const [queryText, setQueryText] = useState<string>('');

  const filteredFixtures = useMemo(() => {
    const q = queryText.trim().toLowerCase();
    return BATCH_6_CATALOG.filter((item) => {
      if (styleFilter !== 'all' && item.style !== styleFilter) return false;
      if (!q) return true;
      return (
        item.id.toLowerCase().includes(q) ||
        item.siteName.toLowerCase().includes(q) ||
        item.summary.toLowerCase().includes(q) ||
        item.variants.some((v) => v.key.toLowerCase().includes(q))
      );
    });
  }, [styleFilter, queryText]);

  const openVariant = (fixtureId: string, query: string) => {
    try {
      window.localStorage.removeItem('__sbx_preview');
    } catch {
      // ignore if restricted
    }
    window.location.href = `/f/${fixtureId}/${query}`;
  };

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      {/* 3-Zone Top Bar Contract */}
      <header className="flex items-center justify-between gap-8 px-8 py-4 bg-white border-b border-slate-200">
        <a
          href="/"
          className="text-lg font-bold tracking-tight text-slate-900 whitespace-nowrap shrink-0"
        >
          Northwind Test Suite
        </a>

        <nav className="hidden md:flex items-center gap-6 text-sm font-medium text-slate-600">
          <a href="#catalog" className="hover:text-slate-900 transition-colors whitespace-nowrap shrink-0">
            Batch 6 Fixtures
          </a>
          <a href="/fixtures.json" className="hover:text-slate-900 transition-colors whitespace-nowrap shrink-0">
            Fixtures Manifest
          </a>
          <a href="/f/check-box-gate/fixture.json" className="hover:text-slate-900 transition-colors whitespace-nowrap shrink-0">
            Sample Contract
          </a>
          <a href="#variants" className="hover:text-slate-900 transition-colors whitespace-nowrap shrink-0">
            Variant Matrix
          </a>
        </nav>

        <div className="flex items-center shrink-0">
          <button
            type="button"
            onClick={() => openVariant('check-box-gate', '?frame=same')}
            className="px-4 py-2 text-xs font-semibold text-white bg-slate-900 rounded-md hover:bg-slate-800 transition-colors cursor-pointer whitespace-nowrap shrink-0"
          >
            Open First Fixture
          </button>
        </div>
      </header>

      <main className="max-w-6xl mx-auto px-8 py-10">
        <section className="pb-8 border-b border-slate-200">
          <div className="text-xs text-slate-500 tabular-nums">
            Kit 2 · Batch 6 · 6 Fixtures · 18 Variants
          </div>
          <h1 className="mt-2 text-3xl font-bold tracking-tight text-slate-900 max-w-2xl">
            Human-Check Stand-In Sign-In Fixtures
          </h1>
          <p className="mt-2 text-base text-slate-600 max-w-2xl">
            Select any page variant below to reset preview state and open the fixture directly with the local preview phone panel.
          </p>

          {/* Interactive Search & Segmented Filter Controls */}
          <div className="mt-6 flex flex-wrap items-center justify-between gap-4">
            <div className="flex flex-wrap items-center gap-1 p-1 bg-slate-200/70 rounded-lg">
              {(['all', 'plain-pages', 'react-app', 'vue-app', 'web-components', 'server-forms', 'jquery-page'] as const).map(
                (style) => (
                  <button
                    key={style}
                    type="button"
                    onClick={() => setStyleFilter(style)}
                    className={`px-3 py-1.5 text-xs font-medium rounded-md transition-colors cursor-pointer whitespace-nowrap shrink-0 ${
                      styleFilter === style
                        ? 'bg-white text-slate-900 shadow-xs'
                        : 'text-slate-600 hover:text-slate-900'
                    }`}
                  >
                    {style === 'all' ? 'All Styles' : style}
                  </button>
                )
              )}
            </div>

            <div className="w-full sm:w-64">
              <label htmlFor="fixture-search" className="sr-only">
                Filter fixtures
              </label>
              <input
                id="fixture-search"
                type="search"
                value={queryText}
                onChange={(e) => setQueryText(e.target.value)}
                placeholder="Search fixture or variant..."
                className="w-full px-3 py-1.5 text-sm bg-white border border-slate-300 rounded-md focus:outline-2 focus:outline-slate-900"
              />
            </div>
          </div>
        </section>

        <section id="catalog" className="mt-8 divide-y divide-slate-200 bg-white border border-slate-200 rounded-lg">
          {filteredFixtures.length === 0 ? (
            <div className="p-10 text-center">
              <p className="text-sm text-slate-600">No fixtures match your current filter.</p>
              <button
                type="button"
                onClick={() => {
                  setStyleFilter('all');
                  setQueryText('');
                }}
                className="mt-3 px-4 py-2 text-xs font-semibold text-slate-900 border border-slate-300 rounded-md hover:bg-slate-50 cursor-pointer"
              >
                Reset Filters
              </button>
            </div>
          ) : (
            <div id="variants" className="divide-y divide-slate-200">
            {filteredFixtures.map((fixture) => (
              <article key={fixture.id} id={`fixture-${fixture.id}`} className="p-6">
                <div className="flex flex-wrap items-baseline justify-between gap-2">
                  <div>
                    <h2 className="text-lg font-semibold text-slate-900">
                      <span className="font-mono text-sm text-slate-500 mr-2 tabular-nums">
                        {fixture.index}.
                      </span>
                      {fixture.id}
                    </h2>
                    <div className="mt-1 text-xs text-slate-500 tabular-nums">
                      <span>{fixture.siteName}</span>
                      <span aria-hidden="true"> · </span>
                      <span>Style: {fixture.style}</span>
                      <span aria-hidden="true"> · </span>
                      <span>Addresses: {fixture.addresses.join(', ')}</span>
                      <span aria-hidden="true"> · </span>
                      <a
                        href={`/f/${fixture.id}/fixture.json`}
                        className="underline hover:text-slate-900"
                      >
                        fixture.json
                      </a>
                    </div>
                  </div>
                </div>

                <p className="mt-2 text-sm text-slate-600">{fixture.summary}</p>

                <div className="mt-4 overflow-x-auto">
                  <table className="w-full text-left border-collapse text-sm">
                    <thead>
                      <tr className="border-b border-slate-200 text-xs text-slate-500">
                        <th className="py-2 pr-4 font-medium w-44">Variant</th>
                        <th className="py-2 pr-4 font-medium">Behavior</th>
                        <th className="py-2 pr-4 font-medium w-48">Start Path</th>
                        <th className="py-2 text-right font-medium w-28">Action</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {fixture.variants.map((variant) => (
                        <tr key={variant.key} className="hover:bg-slate-50/80">
                          <td className="py-2.5 pr-4 font-mono text-xs text-slate-900 whitespace-nowrap">
                            {variant.key}
                          </td>
                          <td className="py-2.5 pr-4 text-slate-700">{variant.description}</td>
                          <td className="py-2.5 pr-4 font-mono text-xs text-slate-500 whitespace-nowrap">
                            /f/{fixture.id}/{variant.query}
                          </td>
                          <td className="py-2.5 text-right">
                            <button
                              type="button"
                              onClick={() => openVariant(fixture.id, variant.query)}
                              className="px-3 py-1.5 text-xs font-medium text-slate-900 bg-slate-100 hover:bg-slate-200 rounded transition-colors cursor-pointer whitespace-nowrap"
                            >
                              Launch
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </article>
            ))}
            </div>
          )}
        </section>
      </main>
    </div>
  );
}
