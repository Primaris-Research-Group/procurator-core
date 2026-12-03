interface VariantLink {
  name: string;
  summary: string;
  href: string;
}

interface PageEntry {
  id: string;
  brand: string;
  style: string;
  about: string;
  variants: VariantLink[];
}

const PAGES: PageEntry[] = [
  {
    id: 'code-only-email',
    brand: 'Contoso Board',
    style: 'react-app',
    about: 'A team app with no password at all: email address followed by an emailed code.',
    variants: [
      {name: 'default', summary: 'Six one-digit boxes that advance automatically', href: '/f/code-only-email/'},
      {name: 'one-box', summary: 'Single code box and Sign in button (cells=1)', href: '/f/code-only-email/?cells=1'},
    ],
  },
  {
    id: 'phone-first-sms',
    brand: 'Fabrikam Ride',
    style: 'vue-app',
    about: 'A ride and delivery app: mobile number first, then a four-digit SMS code or password.',
    variants: [
      {name: 'default', summary: 'Country list + mobile box, then 4-digit code', href: '/f/phone-first-sms/'},
      {name: 'either-box', summary: 'Single phone or email box (box=either)', href: '/f/phone-first-sms/?box=either'},
      {name: 'password-way', summary: 'Leave code screen for password login', href: '/f/phone-first-sms/'},
    ],
  },
  {
    id: 'magic-link-same-browser',
    brand: 'Larkspur Notes',
    style: 'server-forms',
    about: 'A blogging site using an emailed magic link bound to the requesting browser, or a password.',
    variants: [
      {name: 'default', summary: 'Request magic link and open in same browser', href: '/f/magic-link-same-browser/'},
      {name: 'password-way', summary: 'Choose password on chooser screen', href: '/f/magic-link-same-browser/'},
      {name: 'link-only', summary: 'Magic link only (way=link)', href: '/f/magic-link-same-browser/?way=link'},
    ],
  },
  {
    id: 'link-approves-then-retry',
    brand: 'Northwind Guilds',
    style: 'jquery-page',
    about: 'A chat service that requires approving a new location by emailed link before retrying sign-in.',
    variants: [
      {name: 'default', summary: 'New place: approve via emailed link, then log in again', href: '/f/link-approves-then-retry/'},
      {name: 'known-place', summary: 'Known location (seeded place_ok=true)', href: '/f/link-approves-then-retry/'},
    ],
  },
  {
    id: 'method-menu',
    brand: 'Tailspin Clips',
    style: 'react-app',
    about: 'A short-video app opening on a method menu with QR code first, phone SMS code, and password tab.',
    variants: [
      {name: 'default', summary: 'Standalone menu page; email/username + password tab', href: '/f/method-menu/'},
      {name: 'dialog', summary: 'Menu shown as a dialog over front page (menu=dialog)', href: '/f/method-menu/?menu=dialog'},
      {name: 'code-way', summary: 'Phone tab and texted 6-digit code', href: '/f/method-menu/'},
    ],
  },
  {
    id: 'qr-beside-form',
    brand: 'Woodgrove Messenger',
    style: 'web-components',
    about: 'A messaging app with a QR panel beside the sign-in form, full QR view, and 3-digit phone pairing.',
    variants: [
      {name: 'default', summary: 'Sign-in form with QR panel beside it', href: '/f/qr-beside-form/'},
      {name: 'qr-only', summary: 'Opens on QR screen with phone pairing only (only=qr)', href: '/f/qr-beside-form/?only=qr'},
    ],
  },
];

export default function App() {
  return (
    <div className="min-h-screen bg-stone-50 px-6 py-10 text-stone-900">
      <main className="mx-auto max-w-5xl">
        <header className="border-b border-stone-200 pb-6">
          <p className="text-xs font-semibold uppercase tracking-widest text-stone-500">
            Local Sign-In Test Suite · Batch 4
          </p>
          <h1 className="mt-1 text-3xl font-semibold tracking-tight text-stone-900">
            Codes, Emailed Links &amp; QR Mechanics
          </h1>
          <p className="mt-2 max-w-2xl text-sm text-stone-600">
            Six self-contained sign-in fixtures built across React, Vue, server POST forms, jQuery,
            and Web Components. Use the Preview phone panel in the bottom-right corner of each page
            to read codes, open links, approve pairing, or reset preview state between variants.
          </p>
        </header>

        <div className="mt-8 grid gap-5 md:grid-cols-2">
          {PAGES.map((page, index) => (
            <article
              key={page.id}
              className="flex flex-col justify-between rounded-xl border border-stone-200 bg-white p-6 shadow-xs"
            >
              <div>
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono text-xs font-semibold text-stone-500">
                    {index + 1}. {page.id}
                  </span>
                  <span className="rounded border border-stone-200 bg-stone-100 px-2 py-0.5 font-mono text-xs text-stone-700">
                    {page.style}
                  </span>
                </div>
                <h2 className="mt-2 text-lg font-semibold text-stone-900">{page.brand}</h2>
                <p className="mt-1 text-sm text-stone-600">{page.about}</p>
              </div>

              <div className="mt-5 space-y-2 border-t border-stone-100 pt-4">
                {page.variants.map((v) => (
                  <a
                    key={v.name}
                    href={v.href}
                    className="flex items-center justify-between rounded-lg border border-stone-200 px-3 py-2 text-sm hover:border-stone-400 hover:bg-stone-50"
                  >
                    <div>
                      <span className="font-mono text-xs font-semibold text-stone-900">
                        {v.name}
                      </span>{' '}
                      <span className="ml-2 text-xs text-stone-600">{v.summary}</span>
                    </div>
                    <span className="text-xs font-medium text-stone-800">Open &rarr;</span>
                  </a>
                ))}
              </div>
            </article>
          ))}
        </div>
      </main>
    </div>
  );
}
