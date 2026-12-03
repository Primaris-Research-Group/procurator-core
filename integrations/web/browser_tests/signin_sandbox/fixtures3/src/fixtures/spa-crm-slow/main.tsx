import React, {useEffect, useRef, useState} from 'react';
import {createRoot} from 'react-dom/client';
import '../../index.css';

const BASE = '/f/spa-crm-slow';

type CrmScreen = 'loading' | 'signin' | 'account';

function getSubRoute(): string {
  return window.location.pathname.slice(BASE.length).replace(/\/+$/, '') || '/';
}

function SpaCrmSlowApp() {
  const S = window.__sandbox;

  const [screen, setScreen] = useState<CrmScreen>(() => {
    if (S.state.get('signed') === true && getSubRoute() === '/account') {
      return 'account';
    }
    return 'loading';
  });

  const [cookieOpen, setCookieOpen] = useState<boolean>(
    () => S.state.get('cookie_done') !== true,
  );
  const [formGen, setFormGen] = useState(0);
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');

  const redrawnOnceRef = useRef(false);
  const redrawTimerRef = useRef<number | null>(null);
  const submitTimerRef = useRef<number | null>(null);

  useEffect(() => {
    if (screen === 'loading') {
      const id = S.clock.after(4000, () => {
        setScreen('signin');
      });
      return () => S.clock.cancel(id);
    }
    return undefined;
  }, [S, screen]);

  useEffect(() => {
    if (screen === 'account') {
      S.signedIn();
    }
  }, [S, screen]);

  useEffect(() => {
    return () => {
      if (redrawTimerRef.current !== null) {
        S.clock.cancel(redrawTimerRef.current);
      }
      if (submitTimerRef.current !== null) {
        S.clock.cancel(submitTimerRef.current);
      }
    };
  }, [S]);

  const scheduleRedrawIfNeeded = () => {
    if (S.param('redraw') !== '1' || redrawnOnceRef.current) return;
    redrawnOnceRef.current = true;
    redrawTimerRef.current = S.clock.after(1200, () => {
      redrawTimerRef.current = null;
      if (submitTimerRef.current !== null) {
        S.clock.cancel(submitTimerRef.current);
        submitTimerRef.current = null;
      }
      setEmail('');
      setPassword('');
      setErrorMsg('');
      setSubmitting(false);
      setFormGen((g) => g + 1);
    });
  };

  const handleFieldKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    if (e.key.length === 1 || e.key === 'Backspace' || e.key === 'Delete') {
      scheduleRedrawIfNeeded();
    }
  };

  const closeCookieDialog = () => {
    S.state.set('cookie_done', true);
    setCookieOpen(false);
  };

  if (screen === 'loading') {
    return (
      <div className="min-h-screen bg-slate-100 text-slate-900">
        <header className="border-b border-slate-200 bg-white px-8 py-4">
          <div className="h-5 w-36 rounded bg-slate-200 animate-pulse" />
        </header>
        <main
          className="mx-auto max-w-md px-6 py-16"
          data-sandbox-screen="landing:loading"
        >
          <div className="rounded-lg border border-slate-200 bg-white p-8 space-y-5">
            <div className="h-7 w-48 rounded bg-slate-200 animate-pulse" />
            <div className="h-4 w-64 rounded bg-slate-200 animate-pulse" />
            <div className="space-y-2 pt-2">
              <div className="h-4 w-20 rounded bg-slate-200 animate-pulse" />
              <div className="h-10 w-full rounded bg-slate-200 animate-pulse" />
            </div>
            <div className="space-y-2">
              <div className="h-4 w-24 rounded bg-slate-200 animate-pulse" />
              <div className="h-10 w-full rounded bg-slate-200 animate-pulse" />
            </div>
            <div className="h-10 w-full rounded bg-slate-300 animate-pulse" />
          </div>
        </main>
      </div>
    );
  }

  if (screen === 'account') {
    const ownUser = S.private('own_user');
    return (
      <div className="min-h-screen bg-slate-100 text-slate-900">
        <header className="border-b border-slate-200 bg-white px-8 py-4 flex items-center justify-between">
          <span className="text-lg font-semibold text-slate-900">Larkspur CRM</span>
        </header>
        <main className="mx-auto max-w-3xl px-6 py-12">
          <section
            className="rounded-lg border border-slate-200 bg-white p-8"
            data-sandbox-screen="account:account"
          >
            <div className="flex items-center justify-between gap-4 border-b border-slate-200 pb-4 mb-6">
              <span className="font-semibold text-slate-800">Pipeline &amp; Accounts</span>
              <div className="flex items-center gap-3">
                <button
                  type="button"
                  aria-haspopup="menu"
                  className="rounded-md border border-slate-300 bg-slate-50 px-3.5 py-1.5 text-sm font-medium text-slate-800 hover:bg-slate-100 cursor-pointer"
                >
                  {ownUser}
                </button>
                <button
                  type="button"
                  onClick={() => {
                    S.state.clear();
                    setEmail('');
                    setPassword('');
                    setErrorMsg('');
                    setSubmitting(false);
                    window.history.pushState(
                      null,
                      '',
                      `${BASE}/${window.location.search}`,
                    );
                    setScreen('signin');
                  }}
                  className="rounded-md border border-slate-800 bg-white px-3.5 py-1.5 text-sm font-medium text-slate-900 hover:bg-slate-100 cursor-pointer"
                  data-sandbox-control="signout"
                >
                  Sign out
                </button>
              </div>
            </div>
            <h1 className="text-2xl font-semibold text-slate-900 mb-2">
              Quarterly Renewals
            </h1>
            <p className="text-sm text-slate-600">
              12 customer renewals are scheduled for follow-up this week.
            </p>
          </section>
        </main>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-slate-100 text-slate-900">
      <header className="border-b border-slate-200 bg-white px-8 py-4 flex items-center justify-between">
        <span className="text-lg font-semibold text-slate-900">Larkspur CRM</span>
      </header>
      <main className="mx-auto max-w-md px-6 py-14">
        <section
          className="rounded-lg border border-slate-200 bg-white p-8"
          data-sandbox-screen="user_id_password:signin"
        >
          <h1 className="text-2xl font-semibold text-slate-900 mb-1.5">
            Sign in to Larkspur CRM
          </h1>
          <p className="text-sm text-slate-600 mb-6">
            Enter your workspace email and password.
          </p>

          <form
            key={formGen}
            noValidate
            onSubmit={(e) => {
              e.preventDefault();
              if (submitting) return;
              const ok = S.check.user(email) && S.check.password(password);
              setErrorMsg('');
              setSubmitting(true);
              submitTimerRef.current = S.clock.after(8000, () => {
                submitTimerRef.current = null;
                if (ok) {
                  S.state.set('signed', true);
                  setSubmitting(false);
                  window.history.pushState(
                    null,
                    '',
                    `${BASE}/account${window.location.search}`,
                  );
                  setScreen('account');
                } else {
                  setSubmitting(false);
                  setErrorMsg('Invalid email or password.');
                  S.fact('error', 'credentials');
                }
              });
            }}
          >
            <label
              htmlFor="crm-email"
              className="block text-sm font-medium text-slate-800 mb-1.5"
              data-sandbox-role="label:user"
            >
              Email
            </label>
            <input
              id="crm-email"
              type="email"
              autoComplete="username"
              value={email}
              disabled={submitting}
              onKeyDown={handleFieldKeyDown}
              onChange={(e) => {
                scheduleRedrawIfNeeded();
                setEmail(e.target.value);
              }}
              className="mb-4 w-full rounded-md border border-slate-400 bg-white px-3 py-2.5 text-sm text-slate-900 disabled:bg-slate-100 focus:border-slate-900 focus:outline-2 focus:outline-slate-900"
              data-sandbox-role="user"
            />

            <label
              htmlFor="crm-password"
              className="block text-sm font-medium text-slate-800 mb-1.5"
              data-sandbox-role="label:password"
            >
              Password
            </label>
            <input
              id="crm-password"
              type="password"
              autoComplete="current-password"
              value={password}
              disabled={submitting}
              onKeyDown={handleFieldKeyDown}
              onChange={(e) => {
                scheduleRedrawIfNeeded();
                setPassword(e.target.value);
              }}
              className="w-full rounded-md border border-slate-400 bg-white px-3 py-2.5 text-sm text-slate-900 disabled:bg-slate-100 focus:border-slate-900 focus:outline-2 focus:outline-slate-900"
              data-sandbox-role="password"
            />

            <div
              role="alert"
              className="mt-3 min-h-5 text-sm font-medium text-red-700"
              data-sandbox-role="error"
            >
              {errorMsg}
            </div>

            <button
              type="submit"
              disabled={submitting}
              className="mt-3 w-full inline-flex items-center justify-center gap-2.5 rounded-md bg-slate-900 px-4 py-2.5 text-sm font-semibold text-white hover:bg-slate-800 disabled:opacity-80 cursor-pointer"
              data-sandbox-control="submit"
            >
              {submitting && (
                <span
                  aria-hidden="true"
                  className="h-4 w-4 animate-spin rounded-full border-2 border-white/35 border-t-white"
                />
              )}
              <span>Log in</span>
            </button>
          </form>

          {cookieOpen && (
            <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
              <div
                role="dialog"
                aria-modal="true"
                aria-labelledby="crm-cookie-heading"
                className="w-full max-w-md rounded-lg border border-slate-300 bg-white p-6"
              >
                <h2
                  id="crm-cookie-heading"
                  className="text-lg font-semibold text-slate-900 mb-2"
                >
                  Cookies on Larkspur CRM
                </h2>
                <p className="text-sm text-slate-600 mb-5">
                  We use cookies to maintain your workspace session and remember display preferences.
                </p>
                <div className="flex items-center justify-end gap-3">
                  <button
                    type="button"
                    onClick={closeCookieDialog}
                    className="rounded-md border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-800 hover:bg-slate-50 cursor-pointer"
                    data-sandbox-control="cookie_reject"
                  >
                    Decline
                  </button>
                  <button
                    type="button"
                    onClick={closeCookieDialog}
                    className="rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800 cursor-pointer"
                    data-sandbox-control="cookie_accept"
                  >
                    Accept
                  </button>
                </div>
              </div>
            </div>
          )}
        </section>
      </main>
    </div>
  );
}

createRoot(document.getElementById('root')!).render(<SpaCrmSlowApp />);
