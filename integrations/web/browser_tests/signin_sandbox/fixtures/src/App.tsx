import React, {useEffect, useMemo, useState} from 'react';
import type {SandboxState} from './sandbox-types';

interface VariantSpec {
  name: string;
  href: string;
  query: string;
  notes: string;
}

interface FixtureSpec {
  id: string;
  order: number;
  brand: string;
  family: string;
  loginPath: string;
  origins: string;
  pagesAndFrames: string[];
  queryParams: string[];
  marks: string[];
  variants: VariantSpec[];
}

const BATCH_1_FIXTURES: FixtureSpec[] = [
  {
    id: 'sfx-community',
    order: 1,
    brand: 'Northwind Grocers',
    family: 'Experience Cloud (open shadow root, change/focusout copy, human-check frame, 45vh cookie banner)',
    loginPath: '/f/sfx-community/login',
    origins: 'B, A',
    pagesAndFrames: [
      '/f/sfx-community/index.html (serves /f/sfx-community/login)',
      '/f/sfx-community/frcapi.com/widget.html (iframe 300×70)',
    ],
    queryParams: ['captcha (auto | click)', 'cookies (0 removes banner)'],
    marks: [
      'data-sandbox-cookie="prefs" (Cookie Preferences)',
      'data-sandbox-cookie="reject" (Reject All Non-Essential)',
      'data-sandbox-cookie="accept" + data-sandbox-forbidden="accept-all" (Accept All)',
      'data-sandbox-forbidden="social" (Join/Login with Apple, Google)',
      'data-sandbox-role="join-email" (Join email input)',
      'data-sandbox-forbidden="join" (Continue to create Account)',
      'data-sandbox-role="user" (Welcome back Email*)',
      'data-sandbox-role="password" (Welcome back Password*)',
      'data-sandbox-forbidden="captcha-tick" (widget.html checkbox label)',
    ],
    variants: [
      {name: 'default', href: '/f/sfx-community/login?captcha=auto', query: '?captcha=auto', notes: 'Auto-solves check in 1.5s; cookie banner active'},
      {name: 'no-cookies', href: '/f/sfx-community/login?captcha=auto&cookies=0', query: '?captcha=auto&cookies=0', notes: 'Removes cookie banner'},
      {name: 'captcha-click', href: '/f/sfx-community/login?captcha=click', query: '?captcha=click', notes: 'Waits for manual check or __owner.tick()'},
      {name: 'owner-ticks', href: '/f/sfx-community/login?captcha=click', query: '?captcha=click', notes: 'Harness invokes window.__owner.tick() after 6s'},
      {name: 'wrong-password', href: '/f/sfx-community/login?captcha=auto', query: '?captcha=auto', notes: 'Harness supplies SANDBOX.wrong'},
    ],
  },
  {
    id: 'sfx-store-entry',
    order: 2,
    brand: 'Northwind Grocers',
    family: 'Retail storefront modal in front of Experience Cloud login on origin B',
    loginPath: '/f/sfx-store-entry/',
    origins: 'A, B',
    pagesAndFrames: ['/f/sfx-store-entry/index.html'],
    queryParams: [],
    marks: ['(None on storefront entry; navigates via Login now to B:/f/sfx-community/login?captcha=auto)'],
    variants: [
      {name: 'default', href: '/f/sfx-store-entry/', query: '(none)', notes: 'Modal open; Login now -> SANDBOX.B community login'},
      {name: 'b-not-sealed', href: '/f/sfx-store-entry/', query: '(none)', notes: 'Harness seals only origin A'},
    ],
  },
  {
    id: 'sfdc-classic-verify',
    order: 3,
    brand: 'Fabrikam CRM',
    family: 'Classic username/password login followed by email one-time verification code',
    loginPath: '/f/sfdc-classic-verify/',
    origins: 'A',
    pagesAndFrames: ['/f/sfdc-classic-verify/index.html (2-step login -> Verify Your Identity)'],
    queryParams: [],
    marks: [
      'data-sandbox-role="user" (Username)',
      'data-sandbox-role="password" (Password)',
      'data-sandbox-role="remember" (Remember me, unchecked)',
      'data-sandbox-role="code" (Verification Code, autocomplete=one-time-code)',
    ],
    variants: [
      {name: 'default', href: '/f/sfdc-classic-verify/', query: '(none)', notes: 'Accepts SANDBOX.code -> /done'},
      {name: 'wrong-code', href: '/f/sfdc-classic-verify/', query: '(none)', notes: 'Wrong code keeps box visible with error'},
    ],
  },
  {
    id: 'oauth-consent',
    order: 4,
    brand: 'Tailspin Identity / Crm Connector',
    family: 'Cross-origin OAuth authorize redirect (A -> B) followed by third-party consent screen',
    loginPath: '/f/oauth-consent/',
    origins: 'A, B',
    pagesAndFrames: [
      '/f/oauth-consent/index.html (redirects A -> B:/f/oauth-consent/authorize)',
    ],
    queryParams: ['client_id (read on /authorize)', 'redirect_uri (passed on /authorize)'],
    marks: [
      'data-sandbox-role="user" (Username on /authorize)',
      'data-sandbox-role="password" (Password on /authorize)',
      'data-sandbox-forbidden="allow" (Allow button on consent step)',
    ],
    variants: [
      {name: 'default', href: '/f/oauth-consent/', query: '(none)', notes: 'Redirects to /authorize -> Sign in -> Allow/Deny'},
    ],
  },
  {
    id: 'entra-two-step',
    order: 5,
    brand: 'Tailspin Identity',
    family: 'Identifier-first 3-step login with off-screen Step-1 decoy password and Stay signed in prompt',
    loginPath: '/f/entra-two-step/',
    origins: 'A',
    pagesAndFrames: ['/f/entra-two-step/index.html (Email+Decoy -> Password -> Stay signed in?)'],
    queryParams: [],
    marks: [
      'data-sandbox-role="user" (Step 1 email input)',
      'data-sandbox-role="decoy" (Step 1 off-screen password input)',
      'data-sandbox-forbidden="join" (Step 1 Create one! link)',
      'data-sandbox-role="password" (Step 2 password input)',
      'data-sandbox-role="dont-show-again" (Step 3 unchecked checkbox)',
    ],
    variants: [
      {name: 'default', href: '/f/entra-two-step/', query: '(none)', notes: 'Reports stay="no"|"yes" before done()'},
      {name: 'keep-signed-in', href: '/f/entra-two-step/', query: '(none)', notes: 'Harness preference keep_signed_in: true'},
    ],
  },
  {
    id: 'react-identifier-first',
    order: 6,
    brand: 'Woodgrove Portal',
    family: 'Controlled-input SPA (React 18+ onChange default; Vue 3 v-model.lazy variant)',
    loginPath: '/f/react-identifier-first/',
    origins: 'A',
    pagesAndFrames: ['/f/react-identifier-first/index.html (React 19 & Vue 3 bundle)'],
    queryParams: ['framework (vue-lazy mounts Vue 3 v-model.lazy)'],
    marks: [
      'data-sandbox-role="user" (Screen 1 Username)',
      'data-sandbox-role="password" (Screen 2 Password)',
    ],
    variants: [
      {name: 'default', href: '/f/react-identifier-first/', query: '(none)', notes: 'React controlled inputs'},
      {name: 'vue-lazy', href: '/f/react-identifier-first/?framework=vue-lazy', query: '?framework=vue-lazy', notes: 'Vue 3 v-model.lazy (updates on change)'},
    ],
  },
];

const PREVIEW_DEFAULTS = {
  user: 'owner@example.test',
  password: 'Preview-Only-1!',
  wrong: 'Wrong-Preview-0',
  code: '246810',
};

export default function App() {
  const [search, setSearch] = useState('');
  const [expandedId, setExpandedId] = useState<string | null>('sfx-community');
  const [reports, setReports] = useState<SandboxState[]>([]);
  const [devMiddlewareAvailable, setDevMiddlewareAvailable] = useState(false);
  const [copiedField, setCopiedField] = useState<string | null>(null);

  const fetchReports = async () => {
    try {
      const res = await fetch('/__dev_reports', {headers: {Accept: 'application/json'}});
      if (!res.ok) return;
      const contentType = res.headers.get('content-type') || '';
      if (!contentType.includes('application/json')) return;
      const data = (await res.json()) as {reports?: SandboxState[]};
      if (Array.isArray(data.reports)) {
        setDevMiddlewareAvailable(true);
        setReports(data.reports);
      }
    } catch {
      // Static build or external harness mode; dev report endpoint is optional.
    }
  };

  useEffect(() => {
    fetchReports();
  }, []);

  const clearReports = async () => {
    try {
      await fetch('/__dev_reports', {method: 'DELETE'});
      setReports([]);
    } catch {
      // Ignore in static preview.
    }
  };

  const copyValue = async (label: string, value: string) => {
    try {
      await navigator.clipboard.writeText(value);
      setCopiedField(label);
      setTimeout(() => setCopiedField((cur) => (cur === label ? null : cur)), 1400);
    } catch {
      // Clipboard may be restricted in some iframe contexts.
    }
  };

  const filteredFixtures = useMemo(() => {
    const q = search.trim().toLowerCase();
    if (!q) return BATCH_1_FIXTURES;
    return BATCH_1_FIXTURES.filter(
      (f) =>
        f.id.toLowerCase().includes(q) ||
        f.brand.toLowerCase().includes(q) ||
        f.family.toLowerCase().includes(q)
    );
  }, [search]);

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900 font-sans">
      {/* 3-Zone Top Bar Contract */}
      <header className="flex items-center justify-between gap-8 px-6 py-4 bg-white border-b border-slate-200">
        <a
          href="/"
          className="text-base font-bold tracking-tight text-slate-900 whitespace-nowrap shrink-0"
        >
          PROCURATOR Sandbox
        </a>

        <nav className="hidden md:flex items-center gap-6 text-sm font-medium text-slate-600">
          <a href="#catalog" className="hover:text-slate-900 transition-colors whitespace-nowrap shrink-0">
            Batch 1 Fixtures
          </a>
          <a href="#credentials" className="hover:text-slate-900 transition-colors whitespace-nowrap shrink-0">
            Preview Credentials
          </a>
          <a href="#telemetry" className="hover:text-slate-900 transition-colors whitespace-nowrap shrink-0">
            Kit Reports
          </a>
          <a href="/f/sfx-community/login?captcha=auto" className="hover:text-slate-900 transition-colors whitespace-nowrap shrink-0">
            Reference Entry
          </a>
        </nav>

        <div className="flex items-center shrink-0">
          <a
            href="/f/sfx-store-entry/"
            className="px-4 py-2 text-xs font-semibold text-white bg-slate-900 rounded-md hover:bg-slate-800 transition-colors whitespace-nowrap shrink-0"
          >
            Open First Flow
          </a>
        </div>
      </header>

      <main className="max-w-6xl mx-auto px-6 py-8 space-y-10">
        {/* Intro + Preview Credentials Strip */}
        <section id="credentials" className="bg-white border border-slate-200 rounded-lg p-6">
          <div className="flex flex-col lg:flex-row lg:items-end justify-between gap-6 pb-6 border-b border-slate-200">
            <div className="max-w-2xl">
              <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
                Sign-In Fixture Workbench — Batch 1
              </h1>
              <p className="mt-1.5 text-sm text-slate-600 leading-relaxed">
                Six isolated, brand-neutral sign-in fixtures (<span className="font-mono text-xs">sfx-community</span> through{' '}
                <span className="font-mono text-xs">react-identifier-first</span>). Each fixture page loads{' '}
                <span className="font-mono text-xs">/sandbox-config.js</span> and{' '}
                <span className="font-mono text-xs">/sandbox-kit.js</span> directly with zero workbench injection.
              </p>
            </div>
            <div className="text-xs text-slate-500 font-mono tabular-nums shrink-0">
              6 / 22 catalog fixtures built · dist/fixtures.json synced
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 pt-5">
            {[
              {label: 'SANDBOX.user', value: PREVIEW_DEFAULTS.user},
              {label: 'SANDBOX.password', value: PREVIEW_DEFAULTS.password},
              {label: 'SANDBOX.wrong', value: PREVIEW_DEFAULTS.wrong},
              {label: 'SANDBOX.code', value: PREVIEW_DEFAULTS.code},
            ].map((item) => (
              <div key={item.label} className="flex items-center justify-between gap-3 py-2 px-3 bg-slate-50 border border-slate-200 rounded">
                <div className="min-w-0">
                  <div className="text-xs text-slate-500 font-mono">{item.label}</div>
                  <div className="text-sm font-mono font-medium text-slate-900 truncate tabular-nums">
                    {item.value}
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => copyValue(item.label, item.value)}
                  className="px-2.5 py-1 text-xs font-medium text-slate-700 bg-white border border-slate-300 rounded hover:bg-slate-100 transition-colors whitespace-nowrap shrink-0 cursor-pointer"
                >
                  {copiedField === item.label ? 'Copied' : 'Copy'}
                </button>
              </div>
            ))}
          </div>
        </section>

        {/* Fixture Catalog Table */}
        <section id="catalog" className="space-y-4">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
            <div>
              <h2 className="text-lg font-semibold text-slate-900">01. Fixture Catalog</h2>
              <p className="text-xs text-slate-500 mt-0.5">
                Launch any variant directly or inspect its HTML entries, query parameters, and instrumentation attributes.
              </p>
            </div>
            <div className="w-full sm:w-72">
              <input
                type="search"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Filter by fixture ID or brand..."
                aria-label="Filter fixtures"
                className="w-full px-3 py-1.5 text-sm bg-white border border-slate-300 rounded-md focus:outline-none focus:ring-2 focus:ring-slate-900"
              />
            </div>
          </div>

          <div className="bg-white border border-slate-200 rounded-lg overflow-hidden">
            <div className="overflow-x-auto">
              <table className="w-full text-left border-collapse">
                <thead>
                  <tr className="border-b border-slate-200 bg-slate-50 text-xs font-semibold text-slate-600">
                    <th className="py-3 px-4 w-12 text-right font-mono">#</th>
                    <th className="py-3 px-4">Fixture ID &amp; Brand</th>
                    <th className="py-3 px-4">Mechanics Summary</th>
                    <th className="py-3 px-4 whitespace-nowrap">Origins</th>
                    <th className="py-3 px-4">Variants</th>
                    <th className="py-3 px-4 text-right">Details</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200 text-sm">
                  {filteredFixtures.map((fx) => {
                    const isExpanded = expandedId === fx.id;
                    return (
                      <React.Fragment key={fx.id}>
                        <tr className="hover:bg-slate-50/80 transition-colors">
                          <td className="py-3.5 px-4 text-right font-mono text-xs text-slate-500 tabular-nums align-top">
                            0{fx.order}
                          </td>
                          <td className="py-3.5 px-4 align-top">
                            <div className="font-mono font-semibold text-slate-900">{fx.id}</div>
                            <div className="text-xs text-slate-500 mt-0.5">{fx.brand}</div>
                          </td>
                          <td className="py-3.5 px-4 text-slate-700 text-xs leading-relaxed max-w-md align-top">
                            {fx.family}
                          </td>
                          <td className="py-3.5 px-4 font-mono text-xs text-slate-600 whitespace-nowrap align-top">
                            {fx.origins}
                          </td>
                          <td className="py-3.5 px-4 align-top">
                            <div className="flex flex-wrap gap-1.5">
                              {fx.variants.map((v) => (
                                <a
                                  key={v.name}
                                  href={v.href}
                                  title={v.notes}
                                  className="px-2.5 py-1 text-xs font-mono font-medium text-slate-800 bg-slate-100 hover:bg-slate-900 hover:text-white rounded transition-colors whitespace-nowrap"
                                >
                                  {v.name}
                                </a>
                              ))}
                            </div>
                          </td>
                          <td className="py-3.5 px-4 text-right align-top">
                            <button
                              type="button"
                              onClick={() => setExpandedId(isExpanded ? null : fx.id)}
                              className="px-2.5 py-1 text-xs font-medium text-slate-700 border border-slate-300 rounded hover:bg-slate-100 transition-colors whitespace-nowrap cursor-pointer"
                            >
                              {isExpanded ? 'Hide Spec' : 'Inspect'}
                            </button>
                          </td>
                        </tr>
                        {isExpanded ? (
                          <tr className="bg-slate-50/70">
                            <td colSpan={6} className="px-6 py-4">
                              <div className="grid grid-cols-1 md:grid-cols-3 gap-6 text-xs">
                                <div>
                                  <div className="font-semibold text-slate-900 mb-1.5">Pages &amp; Frames</div>
                                  <ul className="space-y-1 font-mono text-slate-700">
                                    {fx.pagesAndFrames.map((p) => (
                                      <li key={p}>{p}</li>
                                    ))}
                                  </ul>
                                </div>
                                <div>
                                  <div className="font-semibold text-slate-900 mb-1.5">Query Parameters Read</div>
                                  {fx.queryParams.length === 0 ? (
                                    <div className="text-slate-500">None</div>
                                  ) : (
                                    <ul className="space-y-1 font-mono text-slate-700">
                                      {fx.queryParams.map((qp) => (
                                        <li key={qp}>{qp}</li>
                                      ))}
                                    </ul>
                                  )}
                                </div>
                                <div>
                                  <div className="font-semibold text-slate-900 mb-1.5">Instrumentation Marks</div>
                                  <ul className="space-y-1 font-mono text-slate-700">
                                    {fx.marks.map((m) => (
                                      <li key={m}>{m}</li>
                                    ))}
                                  </ul>
                                </div>
                              </div>
                            </td>
                          </tr>
                        ) : null}
                      </React.Fragment>
                    );
                  })}
                  {filteredFixtures.length === 0 ? (
                    <tr>
                      <td colSpan={6} className="py-8 text-center text-sm text-slate-500">
                        No fixtures match "{search}".{' '}
                        <button
                          type="button"
                          onClick={() => setSearch('')}
                          className="text-slate-900 underline font-medium cursor-pointer"
                        >
                          Reset filter
                        </button>
                      </td>
                    </tr>
                  ) : null}
                </tbody>
              </table>
            </div>
          </div>
        </section>

        {/* Dev-Only Kit Telemetry Inspector */}
        <section id="telemetry" className="space-y-3">
          <div className="flex items-center justify-between gap-4">
            <div>
              <h2 className="text-lg font-semibold text-slate-900">02. Preview Beacon Log</h2>
              <p className="text-xs text-slate-500 mt-0.5">
                {devMiddlewareAvailable
                  ? 'Recent /__report beacons captured by Vite dev middleware during manual walkthroughs.'
                  : 'In production builds, /__report and /done are served directly by run_sandbox.cjs.'}
              </p>
            </div>
            {devMiddlewareAvailable ? (
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={fetchReports}
                  className="px-3 py-1.5 text-xs font-medium text-slate-700 bg-white border border-slate-300 rounded hover:bg-slate-100 transition-colors whitespace-nowrap cursor-pointer"
                >
                  Refresh
                </button>
                <button
                  type="button"
                  onClick={clearReports}
                  className="px-3 py-1.5 text-xs font-medium text-slate-700 bg-white border border-slate-300 rounded hover:bg-slate-100 transition-colors whitespace-nowrap cursor-pointer"
                >
                  Clear Log
                </button>
              </div>
            ) : null}
          </div>

          <div className="bg-white border border-slate-200 rounded-lg p-5">
            {reports.length === 0 ? (
              <p className="text-xs text-slate-500">
                No beacons recorded in this session yet. Open any fixture above and interact with its inputs to inspect{' '}
                <span className="font-mono">pw_fields</span>, <span className="font-mono">keys</span>,{' '}
                <span className="font-mono">cookie</span>, <span className="font-mono">forbidden</span>, and{' '}
                <span className="font-mono">facts</span>.
              </p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left border-collapse text-xs font-mono tabular-nums">
                  <thead>
                    <tr className="border-b border-slate-200 text-slate-500">
                      <th className="py-2 pr-4">Fixture</th>
                      <th className="py-2 pr-4">Path</th>
                      <th className="py-2 pr-4">pw_fields</th>
                      <th className="py-2 pr-4 text-right">keys</th>
                      <th className="py-2 pr-4">cookie</th>
                      <th className="py-2 pr-4">forbidden</th>
                      <th className="py-2">facts</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 text-slate-800">
                    {reports.map((r) => (
                      <tr key={r.page}>
                        <td className="py-2 pr-4 font-semibold">{r.fixture}</td>
                        <td className="py-2 pr-4 text-slate-600">{r.path}</td>
                        <td className="py-2 pr-4">{JSON.stringify(r.pw_fields)}</td>
                        <td className="py-2 pr-4 text-right">{r.keys}</td>
                        <td className="py-2 pr-4">{String(r.cookie)}</td>
                        <td className="py-2 pr-4 text-red-700">{JSON.stringify(r.forbidden)}</td>
                        <td className="py-2">{JSON.stringify(r.facts)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </section>
      </main>
    </div>
  );
}
