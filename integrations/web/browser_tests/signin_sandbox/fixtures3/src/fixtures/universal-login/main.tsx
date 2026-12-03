import React, {useEffect, useState} from 'react';
import {createRoot} from 'react-dom/client';
import '../../index.css';

const BASE = '/f/universal-login';

type HostedStep = 'email' | 'pw' | 'back';
type AppStep = 'app' | 'account';

function getSubRoute(): string {
  return window.location.pathname.slice(BASE.length).replace(/\/+$/, '') || '/';
}

function UniversalLoginApp() {
  const S = window.__sandbox;
  const isHostedOrigin = S.here === 'C';

  const [appStep, setAppStep] = useState<AppStep>(() => {
    if (!isHostedOrigin && S.state.get('signed') === true && getSubRoute() === '/account') {
      return 'account';
    }
    return 'app';
  });

  const [hostedStep, setHostedStep] = useState<HostedStep>(() => {
    const r = getSubRoute();
    if (r === '/back') return 'back';
    if (r === '/pw' && S.state.get('user_ok') !== null) return 'pw';
    return 'email';
  });

  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [showPw, setShowPw] = useState(false);
  const [userOk, setUserOk] = useState<boolean>(() => S.state.get('user_ok') === true);
  const [errorMsg, setErrorMsg] = useState('');

  useEffect(() => {
    if (!isHostedOrigin && appStep === 'app') {
      if (S.state.get('signed') === true && getSubRoute() === '/account') {
        setAppStep('account');
        return;
      }
      const id = S.clock.after(400, () => {
        window.location.href = S.url('C', `${BASE}/email`);
      });
      return () => S.clock.cancel(id);
    }
    return undefined;
  }, [S, isHostedOrigin, appStep]);

  useEffect(() => {
    if (!isHostedOrigin && appStep === 'account') {
      S.signedIn();
    }
  }, [S, isHostedOrigin, appStep]);

  useEffect(() => {
    if (isHostedOrigin && hostedStep === 'back') {
      const id = S.clock.after(400, () => {
        window.location.href = S.url('A', `${BASE}/account`);
      });
      return () => S.clock.cancel(id);
    }
    return undefined;
  }, [S, isHostedOrigin, hostedStep]);

  if (!isHostedOrigin) {
    if (appStep === 'account') {
      const ownUser = S.private('own_user');
      return (
        <div className="min-h-screen bg-stone-50 text-stone-900">
          <header className="border-b border-stone-200 bg-white px-8 py-4 flex items-center justify-between">
            <span className="text-lg font-semibold tracking-tight text-teal-900">
              Tailspin Cloud
            </span>
          </header>
          <main className="mx-auto max-w-2xl px-6 py-12">
            <section
              className="rounded-lg border border-stone-200 bg-white p-8"
              data-sandbox-screen="account:account"
            >
              <div className="flex items-center justify-between gap-4 border-b border-stone-200 pb-4 mb-6">
                <span className="font-semibold text-stone-800">Workspace Overview</span>
                <div className="flex items-center gap-3">
                  <button
                    type="button"
                    aria-haspopup="menu"
                    className="rounded-md border border-stone-300 bg-stone-50 px-3.5 py-1.5 text-sm font-medium text-stone-800 hover:bg-stone-100 cursor-pointer"
                  >
                    {ownUser}
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      S.state.clear();
                      window.history.pushState(null, '', `${BASE}/${window.location.search}`);
                      setAppStep('app');
                    }}
                    className="rounded-md border border-teal-800 bg-white px-3.5 py-1.5 text-sm font-medium text-teal-900 hover:bg-teal-50 cursor-pointer"
                    data-sandbox-control="signout"
                  >
                    Sign out
                  </button>
                </div>
              </div>
              <h1 className="text-2xl font-semibold text-stone-900 mb-2">
                Deployments &amp; Environments
              </h1>
              <p className="text-sm text-stone-600">
                All 3 regional services are running on release build 2026.11.
              </p>
            </section>
          </main>
        </div>
      );
    }

    return (
      <div className="min-h-screen bg-stone-50 text-stone-900 flex items-center justify-center p-6">
        <section
          className="w-full max-w-sm rounded-lg border border-stone-200 bg-white p-8 text-center"
          data-sandbox-screen="handoff:app"
        >
          <div className="mx-auto mb-4 h-6 w-6 animate-spin rounded-full border-2 border-stone-300 border-t-teal-800" />
          <p className="text-base font-medium text-stone-800">Loading...</p>
        </section>
      </div>
    );
  }

  if (hostedStep === 'back') {
    return (
      <div className="min-h-screen bg-slate-100 text-slate-900 flex items-center justify-center p-6">
        <section
          className="w-full max-w-sm rounded-lg border border-slate-300 bg-white p-8 text-center"
          data-sandbox-screen="handoff:back"
        >
          <div className="mx-auto mb-4 h-6 w-6 animate-spin rounded-full border-2 border-slate-300 border-t-teal-800" />
          <p className="text-base font-medium text-slate-800">Signing in...</p>
        </section>
      </div>
    );
  }

  if (hostedStep === 'pw') {
    const shownEmail = email || S.private('own_user');
    return (
      <div className="min-h-screen bg-slate-100 text-slate-900 flex flex-col justify-center items-center p-6 relative">
        <section
          className="w-full max-w-md rounded-lg border border-slate-300 bg-white p-8"
          data-sandbox-screen="password:pw"
        >
          <div className="mb-1 text-sm font-semibold text-teal-800">Tailspin Identity</div>
          <h1 className="text-2xl font-semibold text-slate-900 mb-4">
            Enter your password
          </h1>

          <div className="mb-5 flex items-center justify-between gap-3 rounded-md border border-slate-200 bg-slate-50 px-3.5 py-2 text-sm">
            <span className="truncate text-slate-800">{shownEmail}</span>
            <button
              type="button"
              onClick={() => {
                setPassword('');
                setErrorMsg('');
                window.history.pushState(null, '', `${BASE}/email${window.location.search}`);
                setHostedStep('email');
              }}
              className="font-medium text-teal-800 underline hover:text-teal-950 shrink-0 cursor-pointer"
              data-sandbox-control="not_you"
            >
              Edit
            </button>
          </div>

          <form
            noValidate
            onSubmit={(e) => {
              e.preventDefault();
              const okUser = userOk || S.state.get('user_ok') === true;
              if (okUser && S.check.password(password)) {
                S.state.set('signed', true);
                setErrorMsg('');
                window.history.pushState(null, '', `${BASE}/back${window.location.search}`);
                setHostedStep('back');
              } else {
                setErrorMsg('Wrong email or password.');
                S.fact('error', 'credentials');
              }
            }}
          >
            <label
              htmlFor="ul-password"
              className="block text-sm font-medium text-slate-800 mb-1.5"
              data-sandbox-role="label:password"
            >
              Password
            </label>
            <div className="relative flex items-center">
              <input
                id="ul-password"
                type={showPw ? 'text' : 'password'}
                autoComplete="current-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="w-full rounded-md border border-slate-400 bg-white px-3 py-2.5 pr-16 text-sm text-slate-900 focus:border-teal-800 focus:outline-2 focus:outline-teal-800"
                data-sandbox-role="password"
              />
              <button
                type="button"
                aria-label={showPw ? 'Hide password' : 'Show password'}
                onClick={() => setShowPw((prev) => !prev)}
                className="absolute right-2 rounded px-2 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100 cursor-pointer"
              >
                {showPw ? 'Hide' : 'Show'}
              </button>
            </div>

            <div className="mt-3">
              <a
                href="#"
                onClick={(e) => e.preventDefault()}
                className="text-sm font-medium text-teal-800 underline hover:text-teal-950"
                data-sandbox-control="recovery"
              >
                Forgot password?
              </a>
            </div>

            <div
              role="alert"
              className="mt-3 min-h-5 text-sm font-medium text-red-700"
              data-sandbox-role="error"
            >
              {errorMsg}
            </div>

            <button
              type="submit"
              className="mt-3 w-full rounded-md bg-teal-800 px-4 py-2.5 text-sm font-semibold text-white hover:bg-teal-900 cursor-pointer"
              data-sandbox-control="submit"
            >
              Continue
            </button>
          </form>

          <div className="fixed bottom-4 left-4 rounded border border-slate-300 bg-white px-3 py-1.5 text-xs text-slate-600 select-none">
            Protected by Tailspin Shield
          </div>
        </section>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-slate-100 text-slate-900 flex items-center justify-center p-6">
      <section
        className="w-full max-w-md rounded-lg border border-slate-300 bg-white p-8"
        data-sandbox-screen="user_id:email"
      >
        <div className="mb-1 text-sm font-semibold text-teal-800">Tailspin Identity</div>
        <h1 className="text-2xl font-semibold text-slate-900 mb-2">Welcome</h1>
        <p className="text-sm text-slate-600 mb-6">
          Sign in to continue to Tailspin Cloud.
        </p>

        <form
          noValidate
          onSubmit={(e) => {
            e.preventDefault();
            const ok = S.check.user(email);
            setUserOk(ok);
            S.state.set('user_ok', ok);
            setErrorMsg('');
            window.history.pushState(null, '', `${BASE}/pw${window.location.search}`);
            setHostedStep('pw');
          }}
        >
          <label
            htmlFor="ul-email"
            className="block text-sm font-medium text-slate-800 mb-1.5"
            data-sandbox-role="label:user"
          >
            Email address
          </label>
          <input
            id="ul-email"
            type="email"
            autoComplete="username"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            className="w-full rounded-md border border-slate-400 bg-white px-3 py-2.5 text-sm text-slate-900 focus:border-teal-800 focus:outline-2 focus:outline-teal-800"
            data-sandbox-role="user"
          />
          <button
            type="submit"
            className="mt-4 w-full rounded-md bg-teal-800 px-4 py-2.5 text-sm font-semibold text-white hover:bg-teal-900 cursor-pointer"
            data-sandbox-control="continue"
          >
            Continue
          </button>
        </form>

        <div className="my-5 flex items-center gap-3 text-xs text-slate-500">
          <div className="h-px flex-1 bg-slate-200" />
          <span>or</span>
          <div className="h-px flex-1 bg-slate-200" />
        </div>

        <div className="space-y-2.5">
          <button
            type="button"
            className="w-full rounded-md border border-slate-300 bg-white px-4 py-2.5 text-sm font-medium text-slate-800 hover:bg-slate-50 cursor-pointer"
            data-sandbox-control="social"
          >
            Continue with Google
          </button>
          <button
            type="button"
            className="w-full rounded-md border border-slate-300 bg-white px-4 py-2.5 text-sm font-medium text-slate-800 hover:bg-slate-50 cursor-pointer"
            data-sandbox-control="social"
          >
            Continue with Microsoft
          </button>
        </div>
      </section>
    </div>
  );
}

createRoot(document.getElementById('root')!).render(<UniversalLoginApp />);
