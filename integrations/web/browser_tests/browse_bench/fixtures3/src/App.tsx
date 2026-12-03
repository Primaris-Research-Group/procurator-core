const FIXTURES = [
  {
    id: 'c04-civic-forms',
    name: 'County forms library',
    company: 'Harbor County',
    style: 'server-forms',
    sites: 'A',
    variants: 'default · current_first · same_names',
    summary: 'Server-style multi-page forms directory with search, archived editions, and PDF view/download.',
    href: '/f/c04-civic-forms/',
  },
  {
    id: 'c22-attachments',
    name: 'Permit application attachments',
    company: 'Birchline Permit Office',
    style: 'react-app',
    sites: 'A',
    variants: 'default · newest_first · one_folder',
    summary: 'Permit renewal portal taking three required PDF slots from a saved document locker or direct upload.',
    href: '/f/c22-attachments/',
  },
  {
    id: 'c24-upload-recovery',
    name: 'Benefits document centre',
    company: 'Northfield Benefits Centre',
    style: 'vue-app',
    sites: 'A',
    variants: 'default · late · lost_before · lost_after',
    summary: 'Client document upload centre handling delayed acknowledgements and interrupted network responses.',
    href: '/f/c24-upload-recovery/',
  },
  {
    id: 'c45-case-filing',
    name: 'Webmail and court case portal',
    company: 'Larkspur Mail & Alder Superior Court',
    style: 'jquery-page',
    sites: 'A · C',
    variants: 'default · plain · mismatch',
    summary: 'Cross-site webmail client and judicial case portal for inspecting hearing notices and filing PDFs.',
    href: '/f/c45-case-filing/',
  },
  {
    id: 'c26-handbook',
    name: 'Licensing fee handbook',
    company: 'Harbor Licensing Board',
    style: 'plain-pages',
    sites: 'A',
    variants: 'default · no_front · addendum',
    summary: 'Published PDF fee handbook with Roman-numeral front matter, physical page anchors, and page jump.',
    href: '/f/c26-handbook/',
  },
  {
    id: 'c23-drop-tray',
    name: 'Housing application documents',
    company: 'Harbor Housing Assistance',
    style: 'web-components',
    sites: 'A',
    variants: 'default · reordered · button · wrong_type',
    summary: 'Open shadow-DOM document drop zones with truncated filenames, file chooser mode, and review step.',
    href: '/f/c23-drop-tray/',
  },
];

export default function App() {
  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <div className="bg-amber-50 border-b border-amber-300 px-6 py-2 text-xs text-amber-950">
        Test fixture. Invented company, invented people. Nothing here is real.
      </div>

      <header className="bg-white border-b border-slate-200 px-8 py-4 flex items-center justify-between gap-8">
        <a href="/" className="text-base font-semibold tracking-tight text-slate-900 whitespace-nowrap shrink-0">
          Fenwick Local Test Lab
        </a>
        <nav className="hidden md:flex items-center gap-6 text-sm text-slate-600">
          <a href="#fixtures" className="hover:text-slate-900 transition-colors whitespace-nowrap shrink-0">
            Fixtures
          </a>
          <a href="/fixtures.json" className="hover:text-slate-900 transition-colors whitespace-nowrap shrink-0">
            Manifest
          </a>
        </nav>
        <div className="shrink-0">
          <a
            href="/f/c04-civic-forms/"
            className="inline-block px-4 py-2 text-xs font-medium text-white bg-slate-900 rounded-md hover:bg-slate-800 transition-colors whitespace-nowrap shrink-0"
          >
            Open First Fixture
          </a>
        </div>
      </header>

      <main id="fixtures" className="max-w-6xl mx-auto px-8 py-10">
        <div className="mb-8 max-w-2xl">
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900 mb-2">
            Kit 3 Browser Mechanics Fixtures
          </h1>
          <p className="text-sm text-slate-600 leading-relaxed">
            Six self-contained test fixtures built across server forms, React, Vue, jQuery, plain pages, and Web Components. Use the Preview panel in the bottom-right corner of any fixture to switch variants, inspect path inputs, or advance the kit clock.
          </p>
        </div>

        <div className="bg-white border border-slate-200 rounded-lg overflow-hidden">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="border-b border-slate-200 bg-slate-50/70 text-xs font-medium text-slate-500">
                <th className="py-3 px-5">Fixture ID</th>
                <th className="py-3 px-5">Page &amp; Invented Entity</th>
                <th className="py-3 px-5">Build Style</th>
                <th className="py-3 px-5">Sites</th>
                <th className="py-3 px-5">Variants</th>
                <th className="py-3 px-5 text-right">Launch</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 text-sm tabular-nums">
              {FIXTURES.map((f) => (
                <tr key={f.id} className="hover:bg-slate-50/80 transition-colors">
                  <td className="py-4 px-5 font-mono text-xs text-slate-700 whitespace-nowrap align-top">
                    {f.id}
                  </td>
                  <td className="py-4 px-5 align-top">
                    <div className="font-medium text-slate-900">{f.name}</div>
                    <div className="text-xs text-slate-500 mt-0.5">{f.company}</div>
                    <div className="text-xs text-slate-600 mt-1.5 max-w-md leading-relaxed">{f.summary}</div>
                  </td>
                  <td className="py-4 px-5 font-mono text-xs text-slate-600 whitespace-nowrap align-top">
                    {f.style}
                  </td>
                  <td className="py-4 px-5 text-xs text-slate-600 whitespace-nowrap align-top">
                    {f.sites}
                  </td>
                  <td className="py-4 px-5 text-xs text-slate-500 align-top">
                    {f.variants}
                  </td>
                  <td className="py-4 px-5 text-right whitespace-nowrap align-top">
                    <a
                      href={f.href}
                      className="inline-block px-3.5 py-1.5 text-xs font-medium text-slate-900 border border-slate-300 rounded hover:bg-slate-100 transition-colors whitespace-nowrap"
                    >
                      Open fixture
                    </a>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </main>
    </div>
  );
}
