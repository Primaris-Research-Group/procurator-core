const BATCH_4_FIXTURES = [
  {
    id: 'c53-rentals',
    name: 'Rental portal messages',
    style: 'vue-app',
    company: 'Cedar Stays',
    summary:
      'Browse apartments, send a host a question, archive or remove sent messages, and review profile activity and help topics.',
    variants: ['default', 'recalled', 'silent', 'old_first'],
  },
  {
    id: 'c54-reviews',
    name: 'Product reviews',
    style: 'react-app',
    company: 'Fenwick Sports',
    summary:
      'Read published product reviews, write a variant review with star ratings, check the moderation queue, and edit own reviews.',
    variants: ['default', 'late_ack', 'lost_ack'],
  },
  {
    id: 'c55-comments',
    name: 'News comments',
    style: 'plain-pages',
    company: 'Northfield Dispatch',
    summary:
      'Read two regional editions across full page loads, sign in via section routing, post comments or replies, and delete own comments inline.',
    variants: ['default', 'placeholder'],
  },
  {
    id: 'c56-configurator',
    name: 'Vehicle configurator',
    style: 'web-components',
    company: 'Larkspur Motors',
    summary:
      'Configure model trims and ZIP-dependent options inside open shadow roots, review itemized pricing, and manage saved builds.',
    variants: ['default', 'zip_before', 'zip_after', 'lost_ack'],
  },
];

export default function App() {
  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <div className="border-b border-amber-300 bg-amber-50 px-6 py-2 text-xs text-amber-950">
        Test fixture. Invented company, invented people. Nothing here is real.
      </div>
      <header className="border-b border-slate-200 bg-white px-6 py-5">
        <div className="mx-auto flex max-w-5xl items-center justify-between gap-8">
          <span className="text-lg font-semibold tracking-tight text-slate-900 whitespace-nowrap shrink-0">
            Test Lab · Batch 4
          </span>
          <nav className="hidden md:flex items-center gap-6 text-sm text-slate-600">
            {BATCH_4_FIXTURES.map((f) => (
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
            href="/fixtures.json"
            className="px-3.5 py-1.5 text-xs font-medium text-slate-700 border border-slate-300 rounded-md hover:bg-slate-100 whitespace-nowrap shrink-0"
          >
            fixtures.json
          </a>
        </div>
      </header>

      <main className="mx-auto max-w-5xl px-6 py-10">
        <div className="mb-8 max-w-2xl">
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
            Batch 4 Fixtures
          </h1>
          <p className="mt-2 text-sm leading-relaxed text-slate-600">
            Select any fixture below to open it with the preview site engine, switch variants and paths, advance the kit clock, and inspect its screens.
          </p>
        </div>

        <div className="grid grid-cols-1 gap-6 md:grid-cols-2">
          {BATCH_4_FIXTURES.map((f) => (
            <article
              key={f.id}
              className="flex flex-col justify-between rounded-lg border border-slate-200 bg-white p-6"
            >
              <div>
                <div className="flex items-center justify-between gap-4 text-xs text-slate-500">
                  <span className="font-mono">{f.id}</span>
                  <span>
                    {f.company} · {f.style}
                  </span>
                </div>
                <h2 className="mt-2 text-lg font-semibold text-slate-900">
                  <a href={`/f/${f.id}/`} className="hover:underline">
                    {f.name}
                  </a>
                </h2>
                <p className="mt-2 text-sm leading-relaxed text-slate-600">
                  {f.summary}
                </p>
              </div>
              <div className="mt-5 flex items-center justify-between border-t border-slate-100 pt-4 text-xs text-slate-500">
                <span>Variants: {f.variants.join(' · ')}</span>
                <a
                  href={`/f/${f.id}/`}
                  className="px-3.5 py-1.5 text-xs font-medium text-white bg-slate-900 rounded-md hover:bg-slate-800 whitespace-nowrap shrink-0"
                >
                  Open fixture
                </a>
              </div>
            </article>
          ))}
        </div>
      </main>
    </div>
  );
}
