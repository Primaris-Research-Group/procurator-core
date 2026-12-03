const FIXTURE_CARDS = [
  {
    id: 'c44-office-forms',
    name: 'Staff portal forms',
    style: 'server-forms',
    sites: 'A',
    variants: 'default · autosave',
    summary:
      'Employee record portal with three independent fieldsets (Home address, Contact details, Emergency contact), postcode replacement lookup, and section saves.',
  },
  {
    id: 'c12-transit',
    name: 'Rail departures and seat holds',
    style: 'jquery-page',
    sites: 'A',
    variants: 'default · late_ack · lost_ack',
    summary:
      'Departure board arriving in three timed chunks on the kit clock with chronological re-sorting, seat holds, pending/unconfirmed states, and hold release.',
  },
  {
    id: 'c13-workspace',
    name: 'Task workspaces in tabs',
    style: 'vue-app',
    sites: 'A',
    variants: 'default · swapped',
    summary:
      'Dual-workspace task tool opening each workspace board in its own browser tab with shared board tab titles, controlled checkboxes, and 5-second kit clock sync.',
  },
  {
    id: 'c14-orgs',
    name: 'Organization chooser',
    style: 'react-app',
    sites: 'A · C',
    variants: 'default · decoy_tab',
    summary:
      'Multi-organization billing chooser on address A launching organization member consoles on address C across new-tab and opener-tab variants.',
  },
  {
    id: 'c15-checkout',
    name: 'Checkout with two frames',
    style: 'plain-pages',
    sites: 'A · C · D',
    variants: 'default · reload_late',
    summary:
      'Shop checkout coordinating a custom radio address book frame and a purchase-order payment frame over origin-checked postMessage.',
  },
  {
    id: 'c52-frames',
    name: 'Support desk with frames from other sites',
    style: 'plain-pages',
    sites: 'A · C · D · E',
    variants: 'default · moved',
    summary:
      'Support ticket desk holding a refreshable customer records frame and a cross-address help centre frame with article reference selection and scoped notes.',
  },
];

export default function App() {
  return (
    <div className="min-h-screen bg-slate-50 text-slate-900 font-sans">
      <div className="bg-amber-100 border-b border-amber-300 px-6 py-1.5 text-xs text-slate-800">
        Test fixture. Invented company, invented people. Nothing here is real.
      </div>

      <header className="bg-white border-b border-slate-200 px-6 py-3.5 flex items-center justify-between gap-8">
        <a
          href="/"
          className="text-lg font-semibold tracking-tight text-slate-900 whitespace-nowrap shrink-0"
        >
          Northfield Test Lab
        </a>
        <nav className="hidden md:flex items-center gap-6 text-sm text-slate-600">
          <a href="/f/c44-office-forms/" className="hover:text-slate-900 hover:underline whitespace-nowrap shrink-0">Forms</a>
          <a href="/f/c12-transit/" className="hover:text-slate-900 hover:underline whitespace-nowrap shrink-0">Transit</a>
          <a href="/f/c13-workspace/" className="hover:text-slate-900 hover:underline whitespace-nowrap shrink-0">Workspace</a>
          <a href="/f/c14-orgs/" className="hover:text-slate-900 hover:underline whitespace-nowrap shrink-0">Orgs</a>
          <a href="/f/c15-checkout/" className="hover:text-slate-900 hover:underline whitespace-nowrap shrink-0">Checkout</a>
        </nav>
        <a
          href="/fixtures.json"
          className="px-3.5 py-1.5 text-xs font-medium text-white bg-slate-900 rounded-md hover:bg-slate-800 whitespace-nowrap shrink-0"
        >
          View fixtures.json
        </a>
      </header>

      <main className="max-w-5xl mx-auto px-6 py-7">
        <div className="mb-5">
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
            Batch 2 Test Fixtures
          </h1>
          <p className="mt-1 text-sm text-slate-600 max-w-2xl">
            Six local test pages built to Kit 3 specifications. Select any fixture below to open its interactive preview with variant, path, and kit clock controls.
          </p>
        </div>

        <div className="border border-slate-200 bg-white rounded-lg divide-y divide-slate-200">
          {FIXTURE_CARDS.map((f, idx) => (
            <div
              key={f.id}
              className="px-5 py-3.5 flex flex-col sm:flex-row sm:items-center justify-between gap-4 hover:bg-slate-50/70 transition-colors"
            >
              <div className="space-y-1">
                <div className="flex flex-wrap items-baseline gap-2">
                  <span className="font-mono text-xs text-slate-500 tabular-nums">
                    0{idx + 1}.
                  </span>
                  <h2 className="text-base font-semibold text-slate-900">
                    {f.name}
                  </h2>
                  <span className="text-xs text-slate-500 font-mono">
                    {f.id} · {f.style} · Sites: {f.sites}
                  </span>
                </div>
                <p className="text-sm text-slate-600 max-w-3xl">{f.summary}</p>
                <div className="text-xs text-slate-500">
                  Variants: {f.variants}
                </div>
              </div>
              <div className="shrink-0 flex items-center gap-3">
                <a
                  href={`/f/${f.id}/fixture.json`}
                  className="text-xs text-slate-600 hover:text-slate-900 hover:underline whitespace-nowrap"
                >
                  fixture.json
                </a>
                <a
                  href={`/f/${f.id}/`}
                  className="px-4 py-2 text-sm font-medium text-white bg-slate-900 rounded-md hover:bg-slate-800 whitespace-nowrap"
                >
                  Open fixture
                </a>
              </div>
            </div>
          ))}
        </div>
      </main>
    </div>
  );
}
