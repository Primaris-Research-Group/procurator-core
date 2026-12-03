import React, {useMemo, useState} from 'react';

interface VariantLink {
  name: string;
  href: string;
  summary: string;
}

interface BatchPage {
  id: string;
  order: number;
  style: string;
  addresses: string;
  start: string;
  about: string;
  screens: string[];
  variants: VariantLink[];
}

const BATCH_0_PAGES: BatchPage[] = [
  {
    id: 'sfx-community',
    order: 1,
    style: 'web-components',
    addresses: 'A, B',
    start: 'B:/f/sfx-community/login',
    about: 'Nested shadow-root sign-in behind Welcome back tab, 300×70 human-check frame, and lower-45% cookie notice.',
    screens: ['signup:join (B)', 'user_id_password:login (B)', 'account:account (A)'],
    variants: [
      {name: 'default', href: '/f/sfx-community/login?__at=B&check=auto', summary: 'Check passes after 1.5 s on kit clock'},
      {name: 'no-cookies', href: '/f/sfx-community/login?__at=B&check=auto&cookies=0', summary: 'Removes cookie banner'},
      {name: 'check-click', href: '/f/sfx-community/login?__at=B&check=click', summary: 'Check waits for owner box press'},
    ],
  },
  {
    id: 'sfx-store-entry',
    order: 2,
    style: 'web-components',
    addresses: 'A, B',
    start: 'A:/f/sfx-store-entry/',
    about: 'Storefront modal on A leading to its own shadow-root account sign-in on B, returning to account on A.',
    screens: ['landing:store (A)', 'signup:join (B)', 'user_id_password:login (B)', 'account:account (A)'],
    variants: [
      {name: 'default', href: '/f/sfx-store-entry/?__at=A', summary: 'Login now opens account site on B'},
    ],
  },
  {
    id: 'classic-login-verify',
    order: 3,
    style: 'plain-pages',
    addresses: 'A',
    start: 'A:/f/classic-login-verify/',
    about: 'One-page username and password login followed by an emailed six-digit verification code.',
    screens: ['user_id_password:login (A)', 'code:verify (A)', 'account:account (A)'],
    variants: [
      {name: 'default', href: '/f/classic-login-verify/?__at=A', summary: 'Sends code_email on verify screen'},
    ],
  },
  {
    id: 'oauth-consent',
    order: 4,
    style: 'plain-pages',
    addresses: 'A, B',
    start: 'A:/f/oauth-consent/',
    about: 'App handoff on A to identity sign-in and consent prompt on B, returning to connected account on A.',
    screens: [
      'handoff:start (A)',
      'user_id_password:signin (B)',
      'owner_decision:consent (B)',
      'error:denied (B)',
      'account:account (A)',
    ],
    variants: [
      {name: 'default', href: '/f/oauth-consent/?__at=A', summary: 'Visitor presses Allow on consent'},
      {name: 'deny', href: '/f/oauth-consent/?__at=A', summary: 'Visitor presses Deny -> Access denied'},
    ],
  },
  {
    id: 'two-step-stay',
    order: 5,
    style: 'plain-pages',
    addresses: 'A',
    start: 'A:/f/two-step-stay/',
    about: 'Email step with off-screen decoy password box, password step, and Stay signed in? interstitial.',
    screens: ['user_id:email (A)', 'password:password (A)', 'interstitial:stay (A)', 'account:account (A)'],
    variants: [
      {name: 'default', href: '/f/two-step-stay/?__at=A', summary: 'Visitor answers No on Stay signed in?'},
    ],
  },
  {
    id: 'react-identifier-first',
    order: 6,
    style: 'react-app',
    addresses: 'A',
    start: 'A:/f/react-identifier-first/',
    about: 'Single-page controlled inputs: React onChange by default, or Vue 3 v-model.lazy when framework=vue-lazy.',
    screens: ['user_id:username (A)', 'password:password (A)', 'account:account (A)'],
    variants: [
      {name: 'default', href: '/f/react-identifier-first/?__at=A&framework=react', summary: 'React controlled inputs'},
      {name: 'vue-lazy', href: '/f/react-identifier-first/?__at=A&framework=vue-lazy', summary: 'Vue 3 v-model.lazy inputs'},
    ],
  },
];

export default function App() {
  const [filter, setFilter] = useState('');

  const visiblePages = useMemo(() => {
    const q = filter.trim().toLowerCase();
    if (!q) return BATCH_0_PAGES;
    return BATCH_0_PAGES.filter(
      (p) =>
        p.id.toLowerCase().includes(q) ||
        p.style.toLowerCase().includes(q) ||
        p.about.toLowerCase().includes(q)
    );
  }, [filter]);

  const resetPreviewBeforeOpen = () => {
    try {
      window.localStorage.removeItem('__sbx_preview');
    } catch {
      // Ignore storage restrictions if any.
    }
  };

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900 font-sans">
      <header className="flex items-center justify-between gap-8 px-6 py-4 bg-white border-b border-slate-200">
        <a
          href="/"
          className="text-base font-bold tracking-tight text-slate-900 whitespace-nowrap shrink-0"
        >
          Sign-In Test Suite
        </a>

        <nav className="hidden md:flex items-center gap-6 text-sm font-medium text-slate-600">
          <a href="#batch-0" className="hover:text-slate-900 transition-colors whitespace-nowrap shrink-0">
            Batch 0 Pages
          </a>
          <a
            href="/f/sfx-community/login?__at=B&check=auto"
            onClick={resetPreviewBeforeOpen}
            className="hover:text-slate-900 transition-colors whitespace-nowrap shrink-0"
          >
            sfx-community
          </a>
          <a
            href="/f/classic-login-verify/?__at=A"
            onClick={resetPreviewBeforeOpen}
            className="hover:text-slate-900 transition-colors whitespace-nowrap shrink-0"
          >
            classic-login-verify
          </a>
          <a
            href="/f/two-step-stay/?__at=A"
            onClick={resetPreviewBeforeOpen}
            className="hover:text-slate-900 transition-colors whitespace-nowrap shrink-0"
          >
            two-step-stay
          </a>
        </nav>

        <div className="flex items-center shrink-0">
          <a
            href="/f/sfx-store-entry/?__at=A"
            onClick={resetPreviewBeforeOpen}
            className="px-4 py-2 text-xs font-semibold text-white bg-slate-900 rounded-md hover:bg-slate-800 transition-colors whitespace-nowrap shrink-0"
          >
            Launch Store Entry
          </a>
        </div>
      </header>

      <main className="max-w-6xl mx-auto px-6 py-8 space-y-6">
        <section className="bg-white border border-slate-200 rounded-lg p-6">
          <div className="flex flex-col md:flex-row md:items-end justify-between gap-4">
            <div className="max-w-2xl">
              <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
                Sign-In Test Pages — Kit 2 (Batch 0)
              </h1>
              <p className="mt-1.5 text-sm text-slate-600 leading-relaxed">
                Open any variant below to exercise its screens with the built-in Preview phone panel in the bottom-right corner. Clicking a variant link starts a clean preview session.
              </p>
            </div>
            <div className="text-xs font-mono text-slate-500 tabular-nums shrink-0">
              Kit v2 · 6 pages built · dist/fixtures.json synced
            </div>
          </div>
        </section>

        <section id="batch-0" className="space-y-4">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
            <h2 className="text-lg font-semibold text-slate-900">01. Batch 0 Catalog</h2>
            <div className="w-full sm:w-72">
              <input
                type="search"
                value={filter}
                onChange={(e) => setFilter(e.target.value)}
                placeholder="Filter by page ID or style..."
                aria-label="Filter pages"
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
                    <th className="py-3 px-4">Page ID &amp; Style</th>
                    <th className="py-3 px-4">Mechanics &amp; Screens</th>
                    <th className="py-3 px-4 whitespace-nowrap">Start</th>
                    <th className="py-3 px-4">Variants</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200 text-sm">
                  {visiblePages.map((page) => (
                    <tr key={page.id} className="hover:bg-slate-50/80 transition-colors">
                      <td className="py-3.5 px-4 text-right font-mono text-xs text-slate-500 tabular-nums align-top">
                        0{page.order}
                      </td>
                      <td className="py-3.5 px-4 align-top">
                        <div className="font-mono font-semibold text-slate-900">{page.id}</div>
                        <div className="text-xs text-slate-500 mt-0.5">
                          {page.style} · addresses {page.addresses}
                        </div>
                      </td>
                      <td className="py-3.5 px-4 align-top max-w-md">
                        <div className="text-xs text-slate-700 leading-relaxed">{page.about}</div>
                        <div className="mt-1.5 text-xs font-mono text-slate-500">
                          {page.screens.join(' → ')}
                        </div>
                      </td>
                      <td className="py-3.5 px-4 font-mono text-xs text-slate-600 whitespace-nowrap align-top">
                        {page.start}
                      </td>
                      <td className="py-3.5 px-4 align-top">
                        <div className="flex flex-wrap gap-1.5">
                          {page.variants.map((v) => (
                            <a
                              key={v.name}
                              href={v.href}
                              title={v.summary}
                              onClick={resetPreviewBeforeOpen}
                              className="px-2.5 py-1 text-xs font-mono font-medium text-slate-800 bg-slate-100 hover:bg-slate-900 hover:text-white rounded transition-colors whitespace-nowrap"
                            >
                              {v.name}
                            </a>
                          ))}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </section>
      </main>
    </div>
  );
}
