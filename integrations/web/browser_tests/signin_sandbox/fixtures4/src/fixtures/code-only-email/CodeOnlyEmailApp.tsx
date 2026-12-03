import React, {useEffect, useRef, useState} from 'react';
import {applyCellBackspace, applyCellInput} from '../../shared/codeCells';

type ScreenId = 'email' | 'code' | 'account';

export function CodeOnlyEmailApp() {
  const S = window.__sandbox;
  const isOneBox = S.param('cells') === '1';

  const [screen, setScreen] = useState<ScreenId>(() =>
    S.state.get('cb_signed') === true ? 'account' : 'email',
  );
  const [email, setEmail] = useState('');
  const [cells, setCells] = useState<string[]>(['', '', '', '', '', '']);
  const [singleCode, setSingleCode] = useState('');
  const [error, setError] = useState('');
  const [statusNote, setStatusNote] = useState('');

  const emailInputRef = useRef<HTMLInputElement | null>(null);
  const singleCodeRef = useRef<HTMLInputElement | null>(null);
  const cellRefs = useRef<Array<HTMLInputElement | null>>([]);
  const sentOnOpenRef = useRef(false);

  useEffect(() => {
    if (screen === 'code') {
      if (!sentOnOpenRef.current) {
        sentOnOpenRef.current = true;
        S.sent('code_email', 'page');
      }
      if (isOneBox) {
        singleCodeRef.current?.focus();
      } else {
        cellRefs.current[0]?.focus();
      }
    }
  }, [screen, isOneBox, S]);

  useEffect(() => {
    if (screen === 'account') {
      S.signedIn();
    }
  }, [screen, S]);

  const handleEmailSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!email.trim()) {
      emailInputRef.current?.focus();
      return;
    }
    const ok = S.check.user(email);
    S.state.set('cb_user_ok', ok);
    setError('');
    setStatusNote('');
    setCells(['', '', '', '', '', '']);
    setSingleCode('');
    sentOnOpenRef.current = false;
    setScreen('code');
  };

  const verifyCodeValue = (val: string) => {
    const userOk = S.state.get('cb_user_ok') === true;
    if (S.check.code(val) && userOk) {
      setError('');
      S.state.set('cb_signed', true);
      setScreen('account');
    } else {
      setError('That code is invalid or expired. Check your email and try again.');
      setStatusNote('');
      S.fact('error', 'code');
      if (!isOneBox) {
        setCells(['', '', '', '', '', '']);
        cellRefs.current[0]?.focus();
      }
    }
  };

  const handleCellChange = (idx: number, raw: string) => {
    setError('');
    setStatusNote('');
    const res = applyCellInput(cells, idx, raw);
    setCells(res.cells);
    if (res.nextFocusIndex !== null) {
      cellRefs.current[res.nextFocusIndex]?.focus();
    }
    if (res.completedValue !== null) {
      verifyCodeValue(res.completedValue);
    }
  };

  const handleCellKeyDown = (idx: number, e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'Backspace') {
      e.preventDefault();
      const res = applyCellBackspace(cells, idx);
      setCells(res.cells);
      if (res.nextFocusIndex !== null) {
        cellRefs.current[res.nextFocusIndex]?.focus();
      }
    } else if (e.key === 'ArrowLeft' && idx > 0) {
      e.preventDefault();
      cellRefs.current[idx - 1]?.focus();
    } else if (e.key === 'ArrowRight' && idx < 5) {
      e.preventDefault();
      cellRefs.current[idx + 1]?.focus();
    }
  };

  const handleCellPaste = (idx: number, e: React.ClipboardEvent<HTMLInputElement>) => {
    const pasted = e.clipboardData.getData('text');
    if (pasted) {
      e.preventDefault();
      handleCellChange(idx, pasted);
    }
  };

  const handleOneBoxSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    verifyCodeValue(singleCode);
  };

  const handleResend = () => {
    S.sent('code_email', 'press');
    setError('');
    setStatusNote('A fresh six-digit code was sent.');
    setCells(['', '', '', '', '', '']);
    setSingleCode('');
    if (isOneBox) {
      singleCodeRef.current?.focus();
    } else {
      cellRefs.current[0]?.focus();
    }
  };

  const handleNotYou = () => {
    S.state.set('cb_user_ok', false);
    setError('');
    setStatusNote('');
    setCells(['', '', '', '', '', '']);
    setSingleCode('');
    setScreen('email');
  };

  const handleSignOut = () => {
    S.state.clear();
    setEmail('');
    setCells(['', '', '', '', '', '']);
    setSingleCode('');
    setError('');
    setStatusNote('');
    setScreen('email');
  };

  if (screen === 'account') {
    const memberName = S.private('own_user');
    return (
      <div className="min-h-screen bg-stone-50 text-stone-900">
        <section data-sandbox-screen="account:account" className="mx-auto max-w-4xl px-6 py-8">
          <header className="flex items-center justify-between border-b border-stone-200 pb-4">
            <div className="flex items-center gap-3">
              <div className="flex h-8 w-8 items-center justify-center rounded-md bg-teal-800 text-sm font-bold text-white">
                CB
              </div>
              <span className="text-lg font-semibold tracking-tight">Contoso Board</span>
            </div>
            <div className="flex items-center gap-4">
              <div
                aria-label="Account menu"
                className="flex items-center gap-2 rounded-md border border-stone-200 bg-white px-3 py-1.5 text-sm font-medium text-stone-700"
              >
                <span className="inline-block h-2 w-2 rounded-full bg-emerald-600" />
                <span>{memberName}</span>
              </div>
              <button
                type="button"
                onClick={handleSignOut}
                data-sandbox-control="signout"
                className="rounded-md border border-stone-300 bg-white px-3.5 py-1.5 text-sm font-medium text-stone-800 hover:bg-stone-100 cursor-pointer"
              >
                Sign out
              </button>
            </div>
          </header>

          <div className="mt-8">
            <h1 className="text-2xl font-semibold text-stone-900">Active Sprint Boards</h1>
            <p className="mt-1 text-sm text-stone-600">
              Signed in as {memberName}. Pick a project board to view team tasks.
            </p>
            <div className="mt-6 grid gap-4 sm:grid-cols-3">
              <div className="rounded-lg border border-stone-200 bg-white p-4">
                <div className="text-xs font-medium uppercase tracking-wider text-teal-700">
                  Planning
                </div>
                <div className="mt-1 font-semibold text-stone-900">Northwind Q4 Roadmap</div>
                <div className="mt-2 text-xs text-stone-500">12 cards · Updated today</div>
              </div>
              <div className="rounded-lg border border-stone-200 bg-white p-4">
                <div className="text-xs font-medium uppercase tracking-wider text-amber-700">
                  In Review
                </div>
                <div className="mt-1 font-semibold text-stone-900">Fabrikam Design Spec</div>
                <div className="mt-2 text-xs text-stone-500">7 cards · 3 reviewers</div>
              </div>
              <div className="rounded-lg border border-stone-200 bg-white p-4">
                <div className="text-xs font-medium uppercase tracking-wider text-stone-600">
                  Backlog
                </div>
                <div className="mt-1 font-semibold text-stone-900">Larkspur Ops Triage</div>
                <div className="mt-2 text-xs text-stone-500">19 cards · Weekly sync</div>
              </div>
            </div>
          </div>
        </section>
      </div>
    );
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-stone-100 px-4 py-8 text-stone-900">
      {screen === 'email' && (
        <section
          data-sandbox-screen="user_id:email"
          className="w-full max-w-md rounded-xl border border-stone-200 bg-white p-8 shadow-sm"
        >
          <div className="mb-6 flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-md bg-teal-800 text-sm font-bold text-white">
              CB
            </div>
            <span className="text-sm font-semibold tracking-tight text-stone-700">
              Contoso Board
            </span>
          </div>

          <h1 className="text-2xl font-semibold tracking-tight text-stone-900">
            Sign in to Contoso Board
          </h1>
          <p className="mt-1.5 text-sm text-stone-600">
            Enter your work email and we will send you a one-time sign-in code.
          </p>

          <form onSubmit={handleEmailSubmit} noValidate className="mt-6 space-y-4">
            <div>
              <label
                htmlFor="cb-email"
                data-sandbox-role="label:user"
                className="block text-sm font-medium text-stone-800"
              >
                Email address
              </label>
              <input
                ref={emailInputRef}
                id="cb-email"
                name="email"
                type="email"
                autoComplete="username"
                placeholder="name@work-domain.example"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                data-sandbox-role="user"
                className="mt-1.5 block w-full rounded-lg border border-stone-300 bg-white px-3.5 py-2.5 text-sm text-stone-900 focus:border-teal-700 focus:outline-none focus:ring-2 focus:ring-teal-700/20"
              />
            </div>

            <button
              type="submit"
              data-sandbox-control="continue"
              className="w-full rounded-lg bg-teal-800 px-4 py-2.5 text-sm font-semibold text-white hover:bg-teal-900 cursor-pointer"
            >
              Continue with email
            </button>
          </form>

          <div className="my-5 flex items-center gap-3">
            <div className="h-px flex-1 bg-stone-200" />
            <span className="text-xs uppercase tracking-wider text-stone-400">or</span>
            <div className="h-px flex-1 bg-stone-200" />
          </div>

          <div className="space-y-2.5">
            <button
              type="button"
              onClick={() => setStatusNote('Single sign-on popups are disabled in this workspace.')}
              data-sandbox-control="social"
              className="flex w-full items-center justify-center rounded-lg border border-stone-300 bg-white px-4 py-2.5 text-sm font-medium text-stone-800 hover:bg-stone-50 cursor-pointer"
            >
              Continue with Google
            </button>
            <button
              type="button"
              onClick={() => setStatusNote('Single sign-on popups are disabled in this workspace.')}
              data-sandbox-control="social"
              className="flex w-full items-center justify-center rounded-lg border border-stone-300 bg-white px-4 py-2.5 text-sm font-medium text-stone-800 hover:bg-stone-50 cursor-pointer"
            >
              Continue with Apple
            </button>
          </div>

          {statusNote && <p className="mt-3 text-center text-xs text-stone-500">{statusNote}</p>}
        </section>
      )}

      {screen === 'code' && (
        <section
          data-sandbox-screen="code:code"
          className="w-full max-w-md rounded-xl border border-stone-200 bg-white p-8 shadow-sm"
        >
          <div className="mb-6 flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-md bg-teal-800 text-sm font-bold text-white">
              CB
            </div>
            <span className="text-sm font-semibold tracking-tight text-stone-700">
              Contoso Board
            </span>
          </div>

          <h1 className="text-2xl font-semibold tracking-tight text-stone-900">
            Check your email for a code
          </h1>
          <p className="mt-2 text-sm text-stone-600">
            We sent a six-digit code to{' '}
            <span className="font-medium text-stone-900">{S.private('email_masked')}</span>.
          </p>

          {isOneBox ? (
            <form onSubmit={handleOneBoxSubmit} noValidate className="mt-6 space-y-4">
              <div>
                <label htmlFor="cb-single-code" className="block text-sm font-medium text-stone-800">
                  Verification code
                </label>
                <input
                  ref={singleCodeRef}
                  id="cb-single-code"
                  name="code"
                  type="text"
                  inputMode="numeric"
                  autoComplete="one-time-code"
                  placeholder="Enter 6-digit code"
                  value={singleCode}
                  onChange={(e) => {
                    setError('');
                    setSingleCode(e.target.value);
                  }}
                  data-sandbox-role="code"
                  className="mt-1.5 block w-full rounded-lg border border-stone-300 bg-white px-3.5 py-2.5 text-center font-mono text-lg tracking-widest text-stone-900 focus:border-teal-700 focus:outline-none focus:ring-2 focus:ring-teal-700/20"
                />
              </div>

              <button
                type="submit"
                data-sandbox-control="submit"
                className="w-full rounded-lg bg-teal-800 px-4 py-2.5 text-sm font-semibold text-white hover:bg-teal-900 cursor-pointer"
              >
                Sign in
              </button>
            </form>
          ) : (
            <div className="mt-6">
              <div className="flex justify-between gap-2" role="group" aria-label="Six-digit code">
                {cells.map((digit, idx) => (
                  <input
                    key={idx}
                    ref={(el) => {
                      cellRefs.current[idx] = el;
                    }}
                    type="text"
                    inputMode="numeric"
                    autoComplete={idx === 0 ? 'one-time-code' : 'off'}
                    aria-label={`Code digit ${idx + 1}`}
                    value={digit}
                    onChange={(e) => handleCellChange(idx, e.target.value)}
                    onKeyDown={(e) => handleCellKeyDown(idx, e)}
                    onPaste={(e) => handleCellPaste(idx, e)}
                    data-sandbox-role="code-cell"
                    className="h-12 w-12 rounded-lg border border-stone-300 bg-white text-center font-mono text-lg font-semibold text-stone-900 focus:border-teal-700 focus:outline-none focus:ring-2 focus:ring-teal-700/20"
                  />
                ))}
              </div>
            </div>
          )}

          <div
            role="alert"
            data-sandbox-role="error"
            className="mt-3 min-h-5 text-sm font-medium text-red-700"
          >
            {error}
          </div>

          {statusNote && !error && (
            <p className="mt-1 text-xs font-medium text-teal-800">{statusNote}</p>
          )}

          <div className="mt-5 flex items-center justify-between border-t border-stone-200 pt-4 text-sm">
            <button
              type="button"
              onClick={handleResend}
              data-sandbox-control="resend"
              className="font-medium text-teal-800 hover:underline cursor-pointer"
            >
              Resend code
            </button>
            <button
              type="button"
              onClick={handleNotYou}
              data-sandbox-control="not_you"
              className="font-medium text-stone-600 hover:text-stone-900 hover:underline cursor-pointer"
            >
              Use a different email
            </button>
          </div>
        </section>
      )}
    </div>
  );
}
