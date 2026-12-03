/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

interface FixtureCardInfo {
  id: string;
  title: string;
  company: string;
  style: string;
  summary: string;
  variants: string[];
}

const BATCH_ZERO_FIXTURES: FixtureCardInfo[] = [
  {
    id: 'r01-grocery',
    title: 'Grocery store',
    company: 'Larkspur Market',
    style: 'react-app',
    summary:
      'Departments, search, product detail out-of-stock substitution choices, Featured carousel clock rotation, late row insertion, infinite shelf scrolling, and cart minimum checkout.',
    variants: ['default', 'moving', 'late_row', 'deep', 'slow_cart'],
  },
  {
    id: 'r02-statements',
    title: 'Statement centre',
    company: 'Northfield Mobile',
    style: 'plain-pages',
    summary:
      'Twelve monthly PDF statements with six document delivery modes (new_tab, late_tab, same_tab, frame, blob_tab, download), balance payment, and paperless agreement.',
    variants: [
      'default',
      'late_tab',
      'same_tab',
      'frame',
      'blob_tab',
      'download',
      'scan',
    ],
  },
  {
    id: 'r03-claim',
    title: 'Claim wizard',
    company: 'Birchline Pet Insurance',
    style: 'vue-app',
    summary:
      'Four-step pet insurance claim wizard with saved draft continuation, overlay custom radios, delayed condition groups, and four veterinary bill uploaders.',
    variants: ['default', 'button', 'drop', 'replaced', 'reject'],
  },
  {
    id: 'c21-widgets',
    title: 'Widget lab',
    company: 'Fenwick Service Desk',
    style: 'web-components',
    summary:
      'Open shadow-root custom elements: locale-aware month calendar date picker, re-indexing searchable branch list, custom time radios, and a keyboard-driven 400-row virtualized table.',
    variants: ['default', 'reindex', 'auto_single', 'locale_gb'],
  },
];

export default function App() {
  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <div className="border-b border-amber-300 bg-amber-50 px-6 py-1.5 text-xs text-slate-800">
        Test fixture. Invented company, invented people. Nothing here is real.
      </div>

      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-5xl items-center justify-between gap-8 px-6 py-4">
          <a
            href="/"
            className="text-lg font-bold tracking-tight text-slate-900 whitespace-nowrap shrink-0"
          >
            Kit 3 Test Lab
          </a>
          <nav className="hidden items-center gap-6 text-sm font-medium text-slate-600 md:flex">
            {BATCH_ZERO_FIXTURES.map((f) => (
              <a
                key={f.id}
                href={`/f/${f.id}/`}
                className="hover:text-slate-900 hover:underline whitespace-nowrap shrink-0"
              >
                {f.id}
              </a>
            ))}
          </nav>
          <a
            href="/f/r01-grocery/"
            className="rounded-md bg-slate-900 px-4 py-2 text-xs font-medium text-white hover:bg-slate-800 whitespace-nowrap shrink-0"
          >
            Open First Fixture
          </a>
        </div>
      </header>

      <main className="mx-auto max-w-5xl px-6 py-12">
        <div className="max-w-2xl">
          <h1 className="text-3xl font-bold tracking-tight text-slate-900">
            Batch 0 Fixtures
          </h1>
          <p className="mt-2 text-base text-slate-600">
            Four local web fixtures built on Lab Kit 3. Open any fixture below to
            try its variants, paths, inputs, and clock controls in the Preview
            panel.
          </p>
        </div>

        <div className="mt-10 divide-y divide-slate-200 rounded-xl border border-slate-200 bg-white">
          {BATCH_ZERO_FIXTURES.map((f) => (
            <div
              key={f.id}
              className="flex flex-col justify-between gap-6 p-6 sm:flex-row sm:items-start"
            >
              <div className="max-w-2xl">
                <div className="flex flex-wrap items-baseline gap-2 text-xs text-slate-500">
                  <span className="font-mono font-semibold text-slate-800">
                    {f.id}
                  </span>
                  <span aria-hidden="true">·</span>
                  <span>{f.style}</span>
                  <span aria-hidden="true">·</span>
                  <span>{f.company}</span>
                </div>
                <h2 className="mt-1 text-xl font-semibold text-slate-900">
                  {f.title}
                </h2>
                <p className="mt-1.5 text-sm leading-relaxed text-slate-600">
                  {f.summary}
                </p>
                <p className="mt-3 text-xs text-slate-500">
                  Variants: {f.variants.join(' · ')}
                </p>
              </div>

              <div className="shrink-0">
                <a
                  href={`/f/${f.id}/`}
                  className="inline-flex items-center rounded-md border border-slate-300 bg-white px-4 py-2 text-sm font-semibold text-slate-900 hover:border-slate-900 hover:bg-slate-50 whitespace-nowrap"
                >
                  Open {f.id} →
                </a>
              </div>
            </div>
          ))}
        </div>
      </main>
    </div>
  );
}
