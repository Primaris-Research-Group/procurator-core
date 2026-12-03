const BATCH_ONE_FIXTURES = [
  {
    id: 'c01-catalog',
    name: 'Lighting store',
    brand: 'Larkspur Lighting',
    style: 'jquery-page',
    summary:
      'Category browsing, sorted product grids with sponsored tiles and banners, product options, and site-backed cart state.',
  },
  {
    id: 'c02-hotels',
    name: 'Hotel directory',
    brand: 'Port Larkspur Stays',
    style: 'react-app',
    summary:
      'Sixty ranked hotels in a virtualized scrolling list, recently viewed strip, amenity filters, interactive map pins, and favourites.',
  },
  {
    id: 'c03-fares',
    name: 'Fare desk',
    brand: 'Northfield Fare Desk',
    style: 'server-forms',
    summary:
      'Multi-page GET form flight search, dual month calendars, fare family comparison, expandable fare rules, separate bag fees table, and fare holds.',
  },
  {
    id: 'c05-mall',
    name: 'Price comparison and three stores',
    brand: 'Alder Compare & Stores',
    style: 'plain-pages',
    summary:
      'Cross-site price comparison hub linking in new tabs to three independent storefronts with distinct themes, live delivery quotes, and per-store carts.',
  },
  {
    id: 'c06-restaurant',
    name: 'Restaurant group',
    brand: 'Juniper Table',
    style: 'vue-app',
    summary:
      'Six restaurant branches with search, step-free filtering, opening hours, nearby branch slot switching, and reservation confirmation.',
  },
  {
    id: 'c07-courses',
    name: 'Course library',
    brand: 'Fenwick Open Courseware',
    style: 'web-components',
    summary:
      'Two-edition course shelf, syllabus panel, custom playlist builder, and canvas-only lesson player driven by the kit clock.',
  },
];

export default function App() {
  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <div className="border-b border-amber-300 bg-amber-50 px-6 py-1.5 text-xs text-amber-950">
        Test fixture. Invented company, invented people. Nothing here is real.
      </div>
      <header className="border-b border-slate-200 bg-white px-6 py-5">
        <div className="mx-auto flex max-w-5xl items-center justify-between gap-8">
          <span className="text-lg font-bold tracking-tight text-slate-900 whitespace-nowrap shrink-0">
            Carbon Test Lab
          </span>
          <span className="text-sm text-slate-600">Kit 3 · Batch 1 Fixtures</span>
        </div>
      </header>
      <main className="mx-auto max-w-5xl px-6 py-10">
        <div className="mb-8 max-w-2xl">
          <h1 className="text-3xl font-bold tracking-tight text-slate-900">
            Batch 1 Test Fixtures
          </h1>
          <p className="mt-2 text-base text-slate-600">
            Select any fixture below to open its entry address with the Lab Kit 3 preview controls.
          </p>
        </div>
        <div className="grid gap-5 sm:grid-cols-2">
          {BATCH_ONE_FIXTURES.map((f) => (
            <article
              key={f.id}
              className="flex flex-col justify-between rounded-lg border border-slate-200 bg-white p-6"
            >
              <div>
                <div className="flex items-center justify-between gap-2 text-xs text-slate-500">
                  <span className="font-mono">{f.id}</span>
                  <span>·</span>
                  <span>{f.style}</span>
                </div>
                <h2 className="mt-2 text-lg font-semibold text-slate-900">
                  {f.name} — {f.brand}
                </h2>
                <p className="mt-2 text-sm leading-relaxed text-slate-600">{f.summary}</p>
              </div>
              <div className="mt-5 pt-3 border-t border-slate-100">
                <a
                  href={`/f/${f.id}/`}
                  className="inline-block rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800 whitespace-nowrap"
                >
                  Open {f.id}
                </a>
              </div>
            </article>
          ))}
        </div>
      </main>
    </div>
  );
}
