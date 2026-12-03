interface VariantLink {
  name: string;
  summary: string;
  href: string;
}

interface FixtureEntry {
  index: string;
  id: string;
  portalName: string;
  style: string;
  about: string;
  note?: string;
  variants: VariantLink[];
}

const BATCH_7_FIXTURES: FixtureEntry[] = [
  {
    index: '01',
    id: 'portal-continue-hidden-password',
    portalName: 'Northwind Patient Portal',
    style: 'jquery-page',
    about:
      'Asks for the username first while the password box already sits in the same form inside a visually hidden wrapper with visibility hidden and out of the tab order until Continue.',
    note: 'Refuses framing by checking window.top and showing a notice when embedded inside an iframe.',
    variants: [
      {
        name: 'default',
        summary: 'Username box usable on load',
        href: '/f/portal-continue-hidden-password/?ready=&passkey=',
      },
      {
        name: 'late',
        summary: 'Username box disabled for 1.5 s after load (clock.after)',
        href: '/f/portal-continue-hidden-password/?ready=late&passkey=',
      },
      {
        name: 'passkey',
        summary: 'Username box offers passkeys when focused',
        href: '/f/portal-continue-hidden-password/?ready=&passkey=1',
      },
    ],
  },
  {
    index: '02',
    id: 'portal-loading-layer',
    portalName: 'Contoso Care',
    style: 'vue-app',
    about:
      'Draws a semi-transparent loading layer with a spinner over already-rendered sign-in boxes for 2 s on open, and optionally again after Next.',
    variants: [
      {
        name: 'default',
        summary: 'Loading layer only when the page opens (2 s)',
        href: '/f/portal-loading-layer/?layer=',
      },
      {
        name: 'again',
        summary: 'Loading layer on open (2 s) and again after Next (1.5 s)',
        href: '/f/portal-loading-layer/?layer=again',
      },
    ],
  },
  {
    index: '03',
    id: 'portal-floating-label',
    portalName: 'Fabrikam Clinic Group',
    style: 'react-app',
    about:
      'Draws Username and Password labels inside each box area until focused, then floats them above the box.',
    variants: [
      {
        name: 'default',
        summary: 'Real label elements tied to their boxes via htmlFor',
        href: '/f/portal-floating-label/?label=label',
      },
      {
        name: 'overlay',
        summary: 'Plain elements over the boxes that focus via click handler',
        href: '/f/portal-floating-label/?label=overlay',
      },
    ],
  },
  {
    index: '04',
    id: 'portal-redrawn-form',
    portalName: 'Tailspin Health Portal',
    style: 'react-app',
    about:
      'Shows a server-rendered sign-in form first, then replaces the form with new elements 1 s after load without carrying over typed text.',
    variants: [
      {
        name: 'default',
        summary: 'Form replaced once, 1 s after load',
        href: '/f/portal-redrawn-form/?redraw=',
      },
      {
        name: 'blur',
        summary: 'Replaced after 1 s, plus username box redrawn on first blur',
        href: '/f/portal-redrawn-form/?redraw=blur',
      },
    ],
  },
  {
    index: '05',
    id: 'portal-classic-one-page',
    portalName: 'Woodgrove Patient Services',
    style: 'server-forms',
    about:
      'Single-page form with method POST that submits itself, reloads, and reads posted(), surrounded by portal links and age notice.',
    variants: [
      {
        name: 'default',
        summary: 'Both username and password boxes empty',
        href: '/f/portal-classic-one-page/?remembered=',
      },
      {
        name: 'remembered',
        summary: 'Username pre-filled via private(own_user) and Remember ticked',
        href: '/f/portal-classic-one-page/?remembered=1',
      },
    ],
  },
  {
    index: '06',
    id: 'portal-timed-out-landing',
    portalName: 'Larkspur Patient Care',
    style: 'plain-pages',
    about:
      'Starts on an inactivity timeout landing screen with a way back to sign in, or opens directly on the username screen.',
    variants: [
      {
        name: 'default',
        summary: 'Opens on the session timed-out screen',
        href: '/f/portal-timed-out-landing/?start=',
      },
      {
        name: 'direct',
        summary: 'Opens directly on the username screen',
        href: '/f/portal-timed-out-landing/?start=direct',
      },
    ],
  },
];

export default function App() {
  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <header className="flex items-center justify-between gap-8 px-8 py-4 bg-white border-b border-slate-200">
        <a
          href="/"
          className="text-lg font-semibold tracking-tight text-slate-900 whitespace-nowrap shrink-0"
        >
          Sign-In Test Suite
        </a>
        <nav className="hidden md:flex items-center gap-6 text-sm text-slate-600">
          <a
            href="#fixtures"
            className="hover:text-slate-900 transition-colors whitespace-nowrap shrink-0"
          >
            Batch 7 Pages
          </a>
          <a
            href="/fixtures.json"
            className="hover:text-slate-900 transition-colors whitespace-nowrap shrink-0"
          >
            fixtures.json
          </a>
        </nav>
        <div className="shrink-0">
          <a
            href="/f/portal-loading-layer/?layer="
            className="px-4 py-2 text-xs font-medium text-white bg-slate-900 rounded-md hover:bg-slate-800 transition-colors whitespace-nowrap shrink-0 inline-block"
          >
            Open Preview
          </a>
        </div>
      </header>

      <main id="fixtures" className="max-w-5xl mx-auto px-8 py-10">
        <div className="mb-8 pb-6 border-b border-slate-200">
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
            Batch 7 Patient-Portal Sign-In Pages
          </h1>
          <p className="mt-2 text-sm text-slate-600 max-w-2xl">
            Six local sign-in fixtures built to Kit 2 specifications across jQuery, Vue,
            React, server-posted forms, and plain script pages.
          </p>
        </div>

        <div className="divide-y divide-slate-200 border border-slate-200 rounded-lg bg-white">
          {BATCH_7_FIXTURES.map((item) => (
            <section key={item.id} className="p-6">
              <div className="flex flex-col md:flex-row md:items-baseline md:justify-between gap-2">
                <div>
                  <h2 className="text-base font-semibold text-slate-900">
                    <span className="font-mono tabular-nums text-slate-400 mr-2">
                      {item.index}.
                    </span>
                    {item.id}
                  </h2>
                  <div className="mt-1 flex flex-wrap items-center gap-2 text-xs text-slate-500">
                    <span>{item.portalName}</span>
                    <span aria-hidden="true">·</span>
                    <span className="font-mono">{item.style}</span>
                    <span aria-hidden="true">·</span>
                    <a
                      href={`/f/${item.id}/fixture.json`}
                      className="underline hover:text-slate-800"
                    >
                      fixture.json
                    </a>
                  </div>
                </div>
              </div>

              <p className="mt-3 text-sm text-slate-700 max-w-3xl">{item.about}</p>
              {item.note ? (
                <p className="mt-1 text-xs text-slate-500">{item.note}</p>
              ) : null}

              <div className="mt-4 flex flex-wrap items-center gap-3">
                {item.variants.map((v) => (
                  <a
                    key={v.name}
                    href={v.href}
                    title={v.summary}
                    className="px-3.5 py-2 text-xs font-medium text-slate-800 bg-slate-100 hover:bg-slate-200 border border-slate-300 rounded-md transition-colors whitespace-nowrap shrink-0"
                  >
                    Variant: {v.name} — {v.summary}
                  </a>
                ))}
              </div>
            </section>
          ))}
        </div>
      </main>
    </div>
  );
}
