import React from 'react';
import {
  BATCH_1_CATALOG,
  BATCH_2_CATALOG,
  buildPreviewHref,
  FixtureEntry,
  VariantEntry,
} from './fixtures-catalog';

function BatchSection({
  id,
  heading,
  subtitle,
  fixtures,
  onOpenVariant,
}: {
  id: string;
  heading: string;
  subtitle: string;
  fixtures: FixtureEntry[];
  onOpenVariant: (
    e: React.MouseEvent<HTMLAnchorElement>,
    fixture: FixtureEntry,
    variant: VariantEntry
  ) => void;
}) {
  return (
    <section id={id} className="py-8">
      <div className="max-w-2xl">
        <h2 className="text-2xl font-semibold tracking-tight text-slate-900">{heading}</h2>
        <p className="mt-2 text-sm text-slate-600">{subtitle}</p>
      </div>

      <div className="mt-6 divide-y divide-slate-200 rounded-lg border border-slate-200 bg-white">
        {fixtures.map((fixture) => (
          <article key={fixture.id} className="p-6">
            <div className="flex flex-col gap-2 sm:flex-row sm:items-baseline sm:justify-between">
              <div>
                <h3 className="text-lg font-semibold text-slate-900">
                  <span className="tabular-nums text-slate-400 mr-2">
                    {String(fixture.index).padStart(2, '0')}.
                  </span>
                  {fixture.id}
                </h3>
                <div className="mt-1 flex flex-wrap items-center gap-2 text-xs text-slate-500">
                  <span>Brand: {fixture.brand}</span>
                  <span aria-hidden="true">·</span>
                  <span>Style: {fixture.style}</span>
                  <span aria-hidden="true">·</span>
                  <span>Addresses: {fixture.addresses.join(', ')}</span>
                  <span aria-hidden="true">·</span>
                  <span className="font-mono">
                    {fixture.startAddress}:{fixture.startPath}
                  </span>
                </div>
              </div>
              <a
                href={`/f/${fixture.id}/fixture.json`}
                className="text-xs font-medium text-slate-600 hover:text-slate-900 hover:underline whitespace-nowrap shrink-0"
              >
                View fixture.json
              </a>
            </div>

            <p className="mt-3 text-sm text-slate-600 max-w-3xl">{fixture.summary}</p>

            <div className="mt-4 overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead>
                  <tr className="border-b border-slate-200 text-xs font-medium text-slate-500">
                    <th className="py-2 pr-4">Variant</th>
                    <th className="py-2 pr-4">Behavior</th>
                    <th className="py-2 pr-4">Parameters / Setup</th>
                    <th className="py-2 text-right">Preview</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {fixture.variants.map((variant) => {
                    const href = buildPreviewHref(fixture, variant);
                    const paramText = [
                      ...(variant.params
                        ? Object.entries(variant.params).map(([k, v]) => `${k}=${v}`)
                        : []),
                      ...(variant.host ? [`host=${variant.host}`] : []),
                      ...(variant.seed
                        ? Object.entries(variant.seed).map(([k, v]) => `seed:${k}=${String(v)}`)
                        : []),
                      ...(variant.totp ? ['totp=true'] : []),
                    ].join(', ');

                    return (
                      <tr key={variant.name} className="hover:bg-slate-50/80">
                        <td className="py-2.5 pr-4 font-mono text-xs font-medium text-slate-900 whitespace-nowrap">
                          {variant.name}
                        </td>
                        <td className="py-2.5 pr-4 text-slate-600">{variant.description}</td>
                        <td className="py-2.5 pr-4 font-mono text-xs text-slate-500 whitespace-nowrap">
                          {paramText || '—'}
                        </td>
                        <td className="py-2.5 text-right whitespace-nowrap">
                          <a
                            href={href}
                            aria-label={`Open ${fixture.id} ${variant.name} variant`}
                            onClick={(e) => onOpenVariant(e, fixture, variant)}
                            className="inline-block rounded border border-slate-300 bg-white px-3 py-1 text-xs font-medium text-slate-800 hover:bg-slate-100 whitespace-nowrap"
                          >
                            Open variant
                          </a>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </article>
        ))}
      </div>
    </section>
  );
}

export default function App() {
  const openVariant = (
    e: React.MouseEvent<HTMLAnchorElement>,
    fixture: FixtureEntry,
    variant: VariantEntry
  ) => {
    e.preventDefault();
    try {
      if (variant.seed || variant.totp) {
        const seededPreview: Record<string, unknown> = {
          params: variant.params ? { ...variant.params } : {},
          state: variant.seed ? { ...variant.seed } : {},
          sends: [],
          clock: 0,
          here: fixture.startAddress,
        };
        if (variant.totp) {
          seededPreview.code = { value: '246810', used: false };
        }
        window.localStorage.setItem('__sbx_preview', JSON.stringify(seededPreview));
      } else {
        window.localStorage.removeItem('__sbx_preview');
      }
    } catch {
      // ignore storage restrictions if any
    }
    window.location.href = buildPreviewHref(fixture, variant);
  };

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-8 px-6 py-4">
          <a
            href="/"
            className="text-lg font-bold tracking-tight text-slate-900 whitespace-nowrap shrink-0"
          >
            Sign-in Mechanics Sandbox
          </a>
          <nav className="hidden md:flex items-center gap-6 text-sm font-medium text-slate-600">
            <a href="#batch-2" className="hover:text-slate-900 whitespace-nowrap shrink-0">
              Batch 2 Fixtures
            </a>
            <a href="#batch-1" className="hover:text-slate-900 whitespace-nowrap shrink-0">
              Batch 1 Fixtures
            </a>
            <a href="/fixtures.json" className="hover:text-slate-900 whitespace-nowrap shrink-0">
              fixtures.json
            </a>
          </nav>
          <div className="shrink-0">
            <a
              href={buildPreviewHref(BATCH_2_CATALOG[0], BATCH_2_CATALOG[0].variants[0])}
              onClick={(e) => openVariant(e, BATCH_2_CATALOG[0], BATCH_2_CATALOG[0].variants[0])}
              className="inline-block rounded-md bg-slate-900 px-4 py-2 text-xs font-semibold text-white hover:bg-slate-800 whitespace-nowrap shrink-0"
            >
              Open Batch 2 First
            </a>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-6 py-6">
        <div className="border-b border-slate-200 pb-6">
          <h1 className="text-3xl font-semibold tracking-tight text-slate-900">
            Sign-in Test Fixtures
          </h1>
          <p className="mt-2 max-w-2xl text-base text-slate-600">
            Twelve isolated sign-in fixtures across Batch 1 and Batch 2. Selecting any variant resets preview state (applying any seed or TOTP setup) and opens its starting address.
          </p>
        </div>

        <BatchSection
          id="batch-2"
          heading="Batch 2 Sign-in Fixtures"
          subtitle="Six multi-domain, federated SSO, workspace-first, account-picker, and institutional discovery flows."
          fixtures={BATCH_2_CATALOG}
          onOpenVariant={openVariant}
        />

        <BatchSection
          id="batch-1"
          heading="Batch 1 Sign-in Fixtures"
          subtitle="Six identifier-first, chooser, code-first, shadow-root, masked-destination, and server-form flows."
          fixtures={BATCH_1_CATALOG}
          onOpenVariant={openVariant}
        />
      </main>
    </div>
  );
}

