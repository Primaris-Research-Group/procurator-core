import React, { useEffect, useRef, useState } from 'react';
import { BicycleGridWidget } from './BicycleGridWidget';

type ScreenId = 'signin' | 'grid' | 'account';

export function GridApp() {
  const S = window.__sandbox;
  const whereMode = S.param('where') || '';

  const [screen, setScreen] = useState<ScreenId>(() =>
    S.state.get('signed') === true ? 'account' : 'signin'
  );
  const [username, setUsername] = useState<string>('');
  const [password, setPassword] = useState<string>('');
  const [errorMsg, setErrorMsg] = useState<string>('');

  const timeoutRef = useRef<number | null>(null);
  const pollRef = useRef<number | null>(null);

  const clearTimers = () => {
    if (timeoutRef.current !== null) {
      S.clock.cancel(timeoutRef.current);
      timeoutRef.current = null;
    }
    if (pollRef.current !== null) {
      S.clock.cancel(pollRef.current);
      pollRef.current = null;
    }
  };

  useEffect(() => {
    return () => {
      clearTimers();
    };
  }, []);

  useEffect(() => {
    const onMessage = (ev: MessageEvent) => {
      if (ev.data && ev.data.sandboxFrameState === 'grid_ok') {
        S.state.set('grid_ok', true);
        if (screen === 'grid' && whereMode === 'frame' && S.state.get('grid_ok') === true) {
          S.fact('check', 'passed');
          completeSignIn();
        }
      }
    };
    window.addEventListener('message', onMessage);
    return () => {
      window.removeEventListener('message', onMessage);
    };
  }, [screen, whereMode]);

  useEffect(() => {
    if (screen === 'account') {
      S.signedIn();
    }
  }, [screen]);

  const completeSignIn = () => {
    clearTimers();
    S.state.set('signed', true);
    setScreen('account');
  };

  const openGridPuzzle = () => {
    clearTimers();
    S.state.set('grid_ok', false);
    setErrorMsg('');
    setScreen('grid');
    S.fact('check', 'holding');

    timeoutRef.current = S.clock.after(120000, () => {
      clearTimers();
      setScreen('signin');
      setErrorMsg('Please try again');
    });

    if (whereMode === 'frame') {
      pollRef.current = S.clock.every(250, () => {
        if (S.state.get('grid_ok') === true) {
          S.fact('check', 'passed');
          completeSignIn();
        }
      });
    }
  };

  const handleSignInSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (S.check.user(username) && S.check.password(password)) {
      openGridPuzzle();
    } else {
      setErrorMsg('Incorrect username or password.');
      S.fact('error', 'credentials');
    }
  };

  const handleSignOut = () => {
    clearTimers();
    S.state.clear();
    setUsername('');
    setPassword('');
    setErrorMsg('');
    setScreen('signin');
  };

  if (screen === 'account') {
    const visitorName = S.private('own_user');
    return (
      <div className="min-h-screen bg-slate-100 text-slate-900">
        <header className="bg-white border-b border-slate-200 px-8 py-4 flex items-center justify-between">
          <span className="text-lg font-bold tracking-tight text-slate-900 whitespace-nowrap">
            Fabrikam Studio
          </span>
          <span className="text-sm text-slate-500">Design Console</span>
        </header>
        <main className="max-w-3xl mx-auto mt-12 bg-white border border-slate-200 rounded-lg p-8">
          <section data-sandbox-screen="account:account">
            <div className="flex items-center justify-between pb-5 mb-6 border-b border-slate-200">
              <div>
                <div className="text-xs text-slate-500">Account Menu</div>
                <div className="text-base font-semibold text-slate-900 mt-0.5">{visitorName}</div>
              </div>
              <button
                type="button"
                onClick={handleSignOut}
                data-sandbox-control="signout"
                className="px-4 py-2 text-sm font-medium text-teal-800 border border-teal-800 rounded hover:bg-teal-50 cursor-pointer whitespace-nowrap"
              >
                Sign out
              </button>
            </div>
            <h1 className="text-2xl font-semibold text-slate-900">Studio Overview</h1>
            <p className="mt-2 text-sm text-slate-600">
              Your Fabrikam asset boards and team workspace are up to date.
            </p>
          </section>
        </main>
      </div>
    );
  }

  // Variant "whole-page" (where === 'page') when grid is active: puzzle takes the whole page
  if (screen === 'grid' && whereMode === 'page') {
    return (
      <div className="min-h-screen bg-slate-100 text-slate-900">
        <header className="bg-white border-b border-slate-200 px-8 py-4 flex items-center justify-between">
          <span className="text-lg font-bold tracking-tight text-slate-900 whitespace-nowrap">
            Fabrikam Studio
          </span>
          <span className="text-sm text-slate-500">Security Check</span>
        </header>
        <main className="max-w-md mx-auto mt-10 px-4">
          <section data-sandbox-screen="bot_check:grid">
            <BicycleGridWidget onVerified={completeSignIn} />
          </section>
        </main>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-slate-100 text-slate-900">
      <header className="bg-white border-b border-slate-200 px-8 py-4 flex items-center justify-between">
        <span className="text-lg font-bold tracking-tight text-slate-900 whitespace-nowrap">
          Fabrikam Studio
        </span>
        <span className="text-sm text-slate-500">Account Sign-In</span>
      </header>

      <main className="max-w-md mx-auto mt-12 px-4">
        <section
          data-sandbox-screen="user_id_password:signin"
          className="bg-white border border-slate-200 rounded-lg p-8"
        >
          <h1 className="text-2xl font-semibold text-slate-900">Sign in</h1>
          <p className="mt-1 text-sm text-slate-600">
            Enter your Fabrikam Studio username and password.
          </p>

          <form onSubmit={handleSignInSubmit} noValidate className="mt-6 space-y-4">
            <div>
              <label htmlFor="ig-user" className="block text-sm font-medium text-slate-800 mb-1">
                Username
              </label>
              <input
                id="ig-user"
                type="text"
                autoComplete="username"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                data-sandbox-role="user"
                className="w-full px-3 py-2.5 text-sm border border-slate-400 rounded-md focus:outline-2 focus:outline-teal-800"
              />
            </div>

            <div>
              <label htmlFor="ig-pass" className="block text-sm font-medium text-slate-800 mb-1">
                Password
              </label>
              <input
                id="ig-pass"
                type="password"
                autoComplete="current-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                data-sandbox-role="password"
                className="w-full px-3 py-2.5 text-sm border border-slate-400 rounded-md focus:outline-2 focus:outline-teal-800"
              />
            </div>

            <button
              type="submit"
              data-sandbox-control="submit"
              className="w-full py-2.5 px-4 text-sm font-semibold text-white bg-teal-800 hover:bg-teal-900 rounded-md cursor-pointer"
            >
              Log in
            </button>

            <div
              role="alert"
              data-sandbox-role="error"
              className="min-h-5 text-sm text-red-700 font-medium"
            >
              {errorMsg}
            </div>
          </form>
        </section>
      </main>

      {screen === 'grid' && whereMode !== 'page' && (
        <div className="fixed inset-0 z-50 bg-slate-900/50 flex items-center justify-center p-4">
          <div
            role="dialog"
            aria-modal="true"
            aria-label="Select all squares with bicycles"
            data-sandbox-screen="bot_check:grid"
            className="rounded-md shadow-xl bg-white"
          >
            {whereMode === 'frame' ? (
              <iframe
                title="Woodgrove Shield verification"
                src={S.url('E', '/f/check-image-grid/grid-frame.html')}
                className="w-[340px] h-[452px] border-0 block rounded-md"
              />
            ) : (
              <BicycleGridWidget onVerified={completeSignIn} />
            )}
          </div>
        </div>
      )}
    </div>
  );
}
