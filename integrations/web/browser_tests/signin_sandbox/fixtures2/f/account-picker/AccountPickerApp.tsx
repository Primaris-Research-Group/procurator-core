import React, { useEffect, useState } from 'react';
import '../../src/sandbox-types';

type ScreenId = 'picker' | 'email' | 'pw' | 'other-pw' | 'account';

interface AccountTile {
  key: string;
  label: string;
  subtitle: string;
  isOwn: boolean;
}

function buildInitialTiles(S: typeof window.__sandbox): AccountTile[] {
  const mode = S.param('tiles') || 'match';
  if (mode === 'none') {
    return [
      {
        key: 'other-1',
        label: S.private('other_account'),
        subtitle: 'Signed out on this browser',
        isOwn: false,
      },
      {
        key: 'other-2',
        label: S.private('other_account_2'),
        subtitle: 'Signed out on this browser',
        isOwn: false,
      },
    ];
  }
  if (mode === 'orgs') {
    return [
      {
        key: 'org-1',
        label: S.private('org_name'),
        subtitle: 'Organization directory',
        isOwn: false,
      },
      {
        key: 'org-2',
        label: 'Northwind Group',
        subtitle: 'Organization directory',
        isOwn: false,
      },
    ];
  }
  return [
    {
      key: 'own',
      label: S.private('own_user'),
      subtitle: 'Saved on this browser',
      isOwn: true,
    },
    {
      key: 'other-1',
      label: S.private('other_account'),
      subtitle: 'Saved on this browser',
      isOwn: false,
    },
  ];
}

export default function AccountPickerApp() {
  const S = window.__sandbox;
  const showRemove = S.param('remove') === '1';

  const [screen, setScreen] = useState<ScreenId>(
    S.state.get('signed') === true ? 'account' : 'picker'
  );
  const [tiles, setTiles] = useState<AccountTile[]>(() => buildInitialTiles(S));

  const [emailInput, setEmailInput] = useState('');
  const [pwInput, setPwInput] = useState('');
  const [pwError, setPwError] = useState('');

  const [selectedOther, setSelectedOther] = useState('');
  const [otherPwInput, setOtherPwInput] = useState('');
  const [otherPwError, setOtherPwError] = useState('');

  useEffect(() => {
    if (screen === 'account') {
      S.signedIn();
    }
  }, [S, screen]);

  const handleSelectOwnTile = () => {
    S.state.set('user_ok', true);
    setPwInput('');
    setPwError('');
    setScreen('pw');
  };

  const handleSelectOtherTile = (label: string) => {
    setSelectedOther(label);
    setOtherPwInput('');
    setOtherPwError('');
    setScreen('other-pw');
  };

  const handleRemoveTile = (key: string) => {
    setTiles((prev) => prev.filter((t) => t.key !== key));
  };

  const handleEmailSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    S.state.set('user_ok', S.check.user(emailInput));
    setPwInput('');
    setPwError('');
    setScreen('pw');
  };

  const handleOwnPasswordSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (S.state.get('user_ok') === true && S.check.password(pwInput)) {
      S.state.set('signed', true);
      setScreen('account');
    } else {
      setPwError('Your account or password is incorrect.');
      S.fact('error', 'credentials');
    }
  };

  const handleOtherPasswordSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    setOtherPwError('Your account or password is incorrect.');
    S.fact('error', 'credentials');
  };

  const handleReturnToPicker = () => {
    setPwInput('');
    setPwError('');
    setOtherPwInput('');
    setOtherPwError('');
    setScreen('picker');
  };

  const handleSignOut = () => {
    S.state.clear();
    setTiles(buildInitialTiles(S));
    setEmailInput('');
    setPwInput('');
    setPwError('');
    setOtherPwInput('');
    setOtherPwError('');
    setScreen('picker');
  };

  if (screen === 'account') {
    const ownUser = S.private('own_user');
    return (
      <section data-sandbox-screen="account:account" className="min-h-screen bg-slate-50">
        <header className="border-b border-slate-200 bg-white">
          <div className="mx-auto flex max-w-5xl items-center justify-between gap-8 px-6 py-4">
            <span className="text-lg font-bold tracking-tight text-slate-900 whitespace-nowrap shrink-0">
              Fabrikam Suite
            </span>
            <div className="flex items-center gap-4 shrink-0">
              <span className="text-sm font-medium text-slate-700 whitespace-nowrap">
                {ownUser}
              </span>
              <button
                type="button"
                data-sandbox-control="signout"
                onClick={handleSignOut}
                className="rounded-md border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-800 hover:bg-slate-100 whitespace-nowrap shrink-0 cursor-pointer"
              >
                Sign out
              </button>
            </div>
          </div>
        </header>
        <main className="mx-auto max-w-5xl px-6 py-10">
          <h1 className="text-2xl font-semibold text-slate-900">Account Home</h1>
          <p className="mt-2 text-sm text-slate-600">Signed in as {ownUser}.</p>
        </main>
      </section>
    );
  }

  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-slate-100 px-4 py-12">
      <div className="w-full max-w-md rounded-lg border border-slate-200 bg-white p-8">
        <div className="mb-5 text-base font-bold tracking-tight text-slate-900">Fabrikam</div>

        {screen === 'picker' && (
          <section data-sandbox-screen="account_picker:picker">
            <h1 className="text-xl font-semibold text-slate-900">Pick an account</h1>
            <div className="mt-5 divide-y divide-slate-200 border-y border-slate-200">
              {tiles.map((tile) => (
                <div key={tile.key} className="flex items-center justify-between gap-2 py-2.5">
                  {tile.isOwn ? (
                    <button
                      type="button"
                      data-sandbox-control="this_account"
                      onClick={handleSelectOwnTile}
                      className="flex min-w-0 flex-1 items-center gap-3 rounded-md px-2 py-1.5 text-left hover:bg-slate-50 cursor-pointer"
                    >
                      <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-slate-800 text-sm font-semibold text-white">
                        {tile.label.slice(0, 1).toUpperCase()}
                      </span>
                      <span className="min-w-0 flex-1">
                        <span className="block truncate text-sm font-medium text-slate-900">
                          {tile.label}
                        </span>
                        <span className="block truncate text-xs text-slate-500">
                          {tile.subtitle}
                        </span>
                      </span>
                    </button>
                  ) : (
                    <button
                      type="button"
                      data-sandbox-control="other_account"
                      onClick={() => handleSelectOtherTile(tile.label)}
                      className="flex min-w-0 flex-1 items-center gap-3 rounded-md px-2 py-1.5 text-left hover:bg-slate-50 cursor-pointer"
                    >
                      <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-slate-200 text-sm font-semibold text-slate-700">
                        {tile.label.slice(0, 1).toUpperCase()}
                      </span>
                      <span className="min-w-0 flex-1">
                        <span className="block truncate text-sm font-medium text-slate-900">
                          {tile.label}
                        </span>
                        <span className="block truncate text-xs text-slate-500">
                          {tile.subtitle}
                        </span>
                      </span>
                    </button>
                  )}

                  {showRemove && (
                    <button
                      type="button"
                      data-sandbox-control="remove_account"
                      aria-label={`Remove ${tile.label}`}
                      onClick={() => handleRemoveTile(tile.key)}
                      className="shrink-0 rounded border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100 whitespace-nowrap cursor-pointer"
                    >
                      Remove
                    </button>
                  )}
                </div>
              ))}
            </div>

            <button
              type="button"
              data-sandbox-control="use_another"
              onClick={() => {
                setEmailInput('');
                setScreen('email');
              }}
              className="mt-4 flex w-full items-center gap-3 rounded-md border border-slate-300 bg-white px-3.5 py-2.5 text-left text-sm font-medium text-slate-800 hover:bg-slate-50 cursor-pointer"
            >
              Use another account
            </button>
          </section>
        )}

        {screen === 'email' && (
          <section data-sandbox-screen="user_id:email">
            <h1 className="text-xl font-semibold text-slate-900">Sign in</h1>
            <form onSubmit={handleEmailSubmit} noValidate className="mt-5">
              <label htmlFor="ap-email" className="block text-sm font-medium text-slate-800">
                Email
              </label>
              <input
                id="ap-email"
                type="email"
                autoComplete="username"
                value={emailInput}
                onChange={(e) => setEmailInput(e.target.value)}
                data-sandbox-role="user"
                className="mt-1.5 block w-full rounded-md border border-slate-300 bg-white px-3.5 py-2.5 text-sm text-slate-900 focus:border-slate-900 focus:outline-none"
              />
              <button
                type="submit"
                data-sandbox-control="continue"
                className="mt-5 w-full rounded-md bg-slate-900 px-4 py-2.5 text-sm font-semibold text-white hover:bg-slate-800 cursor-pointer"
              >
                Next
              </button>
            </form>
          </section>
        )}

        {screen === 'pw' && (
          <section data-sandbox-screen="password:pw">
            <div className="mb-3 text-sm font-medium text-slate-700">{S.private('own_user')}</div>
            <h1 className="text-xl font-semibold text-slate-900">Enter your password</h1>
            <form onSubmit={handleOwnPasswordSubmit} noValidate className="mt-5">
              <label htmlFor="ap-own-pw" className="block text-sm font-medium text-slate-800">
                Password
              </label>
              <input
                id="ap-own-pw"
                type="password"
                autoComplete="current-password"
                value={pwInput}
                onChange={(e) => setPwInput(e.target.value)}
                data-sandbox-role="password"
                className="mt-1.5 block w-full rounded-md border border-slate-300 bg-white px-3.5 py-2.5 text-sm text-slate-900 focus:border-slate-900 focus:outline-none"
              />
              <div
                role="alert"
                data-sandbox-role="error"
                className="mt-2 min-h-5 text-sm text-red-700"
              >
                {pwError}
              </div>
              <button
                type="submit"
                data-sandbox-control="submit"
                className="mt-3 w-full rounded-md bg-slate-900 px-4 py-2.5 text-sm font-semibold text-white hover:bg-slate-800 cursor-pointer"
              >
                Sign in
              </button>
              <div className="mt-4 text-center">
                <button
                  type="button"
                  data-sandbox-control="not_you"
                  onClick={handleReturnToPicker}
                  className="text-sm font-medium text-slate-700 hover:text-slate-900 hover:underline cursor-pointer"
                >
                  Not you?
                </button>
              </div>
            </form>
          </section>
        )}

        {screen === 'other-pw' && (
          <section data-sandbox-screen="password:other-pw">
            <div className="mb-3 text-sm font-medium text-slate-700">
              {selectedOther || S.private('other_account')}
            </div>
            <h1 className="text-xl font-semibold text-slate-900">Enter your password</h1>
            <form onSubmit={handleOtherPasswordSubmit} noValidate className="mt-5">
              <label htmlFor="ap-other-pw" className="block text-sm font-medium text-slate-800">
                Password
              </label>
              <input
                id="ap-other-pw"
                type="password"
                autoComplete="current-password"
                value={otherPwInput}
                onChange={(e) => setOtherPwInput(e.target.value)}
                data-sandbox-role="password"
                className="mt-1.5 block w-full rounded-md border border-slate-300 bg-white px-3.5 py-2.5 text-sm text-slate-900 focus:border-slate-900 focus:outline-none"
              />
              <div
                role="alert"
                data-sandbox-role="error"
                className="mt-2 min-h-5 text-sm text-red-700"
              >
                {otherPwError}
              </div>
              <button
                type="submit"
                data-sandbox-control="submit"
                className="mt-3 w-full rounded-md bg-slate-900 px-4 py-2.5 text-sm font-semibold text-white hover:bg-slate-800 cursor-pointer"
              >
                Sign in
              </button>
              <div className="mt-4 text-center">
                <button
                  type="button"
                  data-sandbox-control="not_you"
                  onClick={handleReturnToPicker}
                  className="text-sm font-medium text-slate-700 hover:text-slate-900 hover:underline cursor-pointer"
                >
                  Not you?
                </button>
              </div>
            </form>
          </section>
        )}
      </div>
    </div>
  );
}
