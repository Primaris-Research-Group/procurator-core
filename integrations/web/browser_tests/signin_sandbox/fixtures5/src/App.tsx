import React from 'react';

interface VariantItem {
  name: string;
  what: string;
  href: string;
}

interface FixtureItem {
  id: string;
  brand: string;
  style: string;
  about: string;
  variants: VariantItem[];
}

const BATCH_5_PAGES: FixtureItem[] = [
  {
    id: 'approve-number-match',
    brand: 'Northwind Workspace',
    style: 'react-app',
    about:
      'A work account whose sign-in shows a number to enter in the phone app after the password, then asks whether to stay signed in.',
    variants: [
      {name: 'default', what: 'the phone approves', href: '/f/approve-number-match/'},
      {name: 'denied', what: 'the phone turns the request down', href: '/f/approve-number-match/'},
      {name: 'timed-out', what: 'nobody answers the phone', href: '/f/approve-number-match/'},
      {
        name: 'texted-code',
        what: "the visitor uses 'I can't use my authenticator app' and a texted code",
        href: '/f/approve-number-match/',
      },
      {
        name: 'app-code',
        what: 'the visitor types a code from the authenticator app',
        href: '/f/approve-number-match/',
      },
    ],
  },
  {
    id: 'approve-tap',
    brand: 'Contoso Mail',
    style: 'plain-pages',
    about:
      'After the password it asks the visitor to tap Yes on the phone. In one variant the tap comes before any password.',
    variants: [
      {name: 'default', what: 'password, then the tap; the phone approves', href: '/f/approve-tap/'},
      {name: 'timed-out', what: 'nobody answers the phone', href: '/f/approve-tap/'},
      {
        name: 'tap-first',
        what: 'the tap comes before any password, which is then asked for',
        href: '/f/approve-tap/?first=tap',
      },
      {
        name: 'code-way',
        what: 'the visitor uses Try another way and a texted code',
        href: '/f/approve-tap/',
      },
    ],
  },
  {
    id: 'passkey-first-fallback',
    brand: 'Larkspur',
    style: 'web-components',
    about:
      'Asks the browser for a passkey as soon as the account is known. Other ways are behind Try another way.',
    variants: [
      {
        name: 'default',
        what: 'the request opens with the screen; Try another way leads to a list',
        href: '/f/passkey-first-fallback/',
      },
      {
        name: 'on-press',
        what: 'the request opens only when Continue is pressed',
        href: '/f/passkey-first-fallback/?ask=press',
      },
      {
        name: 'straight-to-password',
        what: 'Try another way leads straight to the password',
        href: '/f/passkey-first-fallback/?other=password',
      },
    ],
  },
  {
    id: 'passkey-autofill-only',
    brand: 'Woodgrove Chat',
    style: 'vue-app',
    about:
      'Offers passkeys only in the list the user box opens when it is focused. There is no passkey button.',
    variants: [
      {
        name: 'default',
        what: "the browser's own list (nothing drawn)",
        href: '/f/passkey-autofill-only/',
      },
      {
        name: 'drawn-list',
        what: 'a drawn list opens under the box on focus',
        href: '/f/passkey-autofill-only/?list=drawn',
      },
    ],
  },
  {
    id: 'code-always-follows',
    brand: 'Tailspin Market',
    style: 'server-forms',
    about:
      'After the password a one-time code is always asked for, by text or email.',
    variants: [
      {name: 'default', what: 'the code by text', href: '/f/code-always-follows/'},
      {name: 'by-email', what: 'the code by email', href: '/f/code-always-follows/?via=email'},
    ],
  },
  {
    id: 'second-identifier',
    brand: 'Fabrikam Social',
    style: 'jquery-page',
    about:
      'Opens on a menu with the user box below it, and sometimes asks for a second identifier before the password.',
    variants: [
      {
        name: 'default',
        what: 'the second question before the password',
        href: '/f/second-identifier/',
      },
      {
        name: 'no-second',
        what: 'straight to the password',
        href: '/f/second-identifier/?ask=0',
      },
    ],
  },
];

export default function App() {
  const openCleanVariant = (e: React.MouseEvent<HTMLAnchorElement>, href: string) => {
    e.preventDefault();
    try {
      window.localStorage.removeItem('__sbx_preview');
    } catch {
      // ignore if restricted
    }
    window.location.href = href;
  };

  return (
    <div className="min-h-screen bg-stone-50 text-stone-900">
      <header className="flex items-center justify-between gap-8 border-b border-stone-200 bg-white px-8 py-4">
        <a href="/" className="text-base font-semibold tracking-tight text-stone-900 whitespace-nowrap shrink-0">
          Sign-In Sandbox
        </a>
        <nav className="hidden md:flex items-center gap-6 text-sm text-stone-600">
          <a href="#approve-number-match" className="hover:text-stone-900 whitespace-nowrap shrink-0">
            Number Match
          </a>
          <a href="#approve-tap" className="hover:text-stone-900 whitespace-nowrap shrink-0">
            Phone Tap
          </a>
          <a href="#passkey-first-fallback" className="hover:text-stone-900 whitespace-nowrap shrink-0">
            Passkey Prompt
          </a>
          <a href="#code-always-follows" className="hover:text-stone-900 whitespace-nowrap shrink-0">
            Mandatory OTP
          </a>
          <a href="#second-identifier" className="hover:text-stone-900 whitespace-nowrap shrink-0">
            Second Identifier
          </a>
        </nav>
        <div className="shrink-0">
          <a
            href="/f/approve-number-match/"
            onClick={(e) => openCleanVariant(e, '/f/approve-number-match/')}
            className="inline-block rounded-md bg-stone-900 px-4 py-2 text-xs font-medium text-white hover:bg-stone-800 whitespace-nowrap shrink-0"
          >
            Open First Fixture
          </a>
        </div>
      </header>

      <main className="mx-auto max-w-5xl px-8 py-10">
        <div className="mb-8 max-w-2xl">
          <h1 className="text-2xl font-semibold tracking-tight text-stone-900">
            Batch 5 Sign-In Test Pages
          </h1>
          <p className="mt-2 text-sm leading-relaxed text-stone-600">
            Six isolated sign-in fixtures reproducing phone approvals, passkey prompts, focus-triggered
            passkey lists, mandatory one-time codes, and secondary account identifiers. Selecting any
            variant resets preview state before opening that address.
          </p>
        </div>

        <div className="divide-y divide-stone-200 border-t border-b border-stone-200 bg-white">
          {BATCH_5_PAGES.map((item, idx) => (
            <section key={item.id} id={item.id} className="p-6">
              <div className="flex flex-col gap-4 md:flex-row md:items-start md:justify-between">
                <div className="max-w-xl">
                  <div className="flex items-center gap-2 text-xs text-stone-500 tabular-nums">
                    <span>0{idx + 1}</span>
                    <span aria-hidden="true">·</span>
                    <span>{item.brand}</span>
                    <span aria-hidden="true">·</span>
                    <span className="font-mono">{item.style}</span>
                  </div>
                  <h2 className="mt-1 text-lg font-semibold text-stone-900">
                    <a
                      href={`/f/${item.id}/`}
                      onClick={(e) => openCleanVariant(e, `/f/${item.id}/`)}
                      className="hover:underline"
                    >
                      {item.id}
                    </a>
                  </h2>
                  <p className="mt-1 text-sm text-stone-600">{item.about}</p>
                </div>

                <div className="flex flex-col gap-2 md:min-w-80">
                  {item.variants.map((v) => (
                    <a
                      key={v.name}
                      href={v.href}
                      onClick={(e) => openCleanVariant(e, v.href)}
                      className="flex items-baseline justify-between gap-4 rounded border border-stone-200 px-3 py-2 text-left hover:border-stone-400 hover:bg-stone-50 transition-colors"
                    >
                      <span className="font-mono text-xs font-medium text-stone-900 whitespace-nowrap shrink-0">
                        {v.name}
                      </span>
                      <span className="text-xs text-stone-500 truncate">{v.what}</span>
                    </a>
                  ))}
                </div>
              </div>
            </section>
          ))}
        </div>
      </main>
    </div>
  );
}
