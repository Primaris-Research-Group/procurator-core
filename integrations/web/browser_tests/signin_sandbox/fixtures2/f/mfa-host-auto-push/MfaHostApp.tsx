import React, { useEffect, useRef, useState } from 'react';
import '../../src/sandbox-types';

type ScreenA = 'signin' | 'account';
type ScreenD = 'prompt' | 'options' | 'passcode' | 'device' | 'timeout' | 'back';

const BASE = '/f/mfa-host-auto-push';

function HostAddressApp() {
  const S = window.__sandbox;
  const isAccountRoute =
    window.location.pathname.endsWith('/account') && S.state.get('signed') === true;
  const [screen, setScreen] = useState<ScreenA>(
    isAccountRoute || S.state.get('signed') === true ? 'account' : 'signin'
  );
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [errorMsg, setErrorMsg] = useState('');

  useEffect(() => {
    if (screen === 'account') {
      S.signedIn();
    }
  }, [S, screen]);

  const handleLogin = (e: React.FormEvent) => {
    e.preventDefault();
    if (S.check.user(username) && S.check.password(password)) {
      S.state.set('pw_ok', true);
      S.state.set('push_sent', false);
      window.location.href = S.url('D', `${BASE}/mfa`);
    } else {
      setErrorMsg('Invalid username or password.');
      S.fact('error', 'credentials');
    }
  };

  const handleSignOut = () => {
    S.state.clear();
    setUsername('');
    setPassword('');
    setErrorMsg('');
    setScreen('signin');
  };

  if (screen === 'account') {
    const ownUser = S.private('own_user');
    return (
      <section data-sandbox-screen="account:account" className="min-h-screen bg-slate-50">
        <header className="border-b border-slate-200 bg-white">
          <div className="mx-auto flex max-w-5xl items-center justify-between gap-8 px-6 py-4">
            <span className="text-lg font-bold tracking-tight text-slate-900 whitespace-nowrap shrink-0">
              Contoso Cloud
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
          <h1 className="text-2xl font-semibold text-slate-900">Workspace Dashboard</h1>
          <p className="mt-2 text-sm text-slate-600">
            Signed in as {ownUser}. Multi-factor verification is active for this session.
          </p>
        </main>
      </section>
    );
  }

  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-slate-100 px-4 py-12">
      <div className="w-full max-w-md rounded-lg border border-slate-200 bg-white p-8">
        <div className="mb-5 text-base font-bold tracking-tight text-slate-900">Contoso Cloud</div>
        <section data-sandbox-screen="user_id_password:signin">
          <h1 className="text-xl font-semibold text-slate-900">Account Log In</h1>
          <form onSubmit={handleLogin} noValidate className="mt-5">
            <div className="mb-4">
              <label htmlFor="mfa-user" className="block text-sm font-medium text-slate-800">
                Username
              </label>
              <input
                id="mfa-user"
                type="text"
                autoComplete="username"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                data-sandbox-role="user"
                className="mt-1.5 block w-full rounded-md border border-slate-300 bg-white px-3.5 py-2.5 text-sm text-slate-900 focus:border-slate-800 focus:outline-none"
              />
            </div>
            <div className="mb-2">
              <label htmlFor="mfa-pw" className="block text-sm font-medium text-slate-800">
                Password
              </label>
              <input
                id="mfa-pw"
                type="password"
                autoComplete="current-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                data-sandbox-role="password"
                className="mt-1.5 block w-full rounded-md border border-slate-300 bg-white px-3.5 py-2.5 text-sm text-slate-900 focus:border-slate-800 focus:outline-none"
              />
            </div>
            <div role="alert" data-sandbox-role="error" className="min-h-5 text-sm text-red-700">
              {errorMsg}
            </div>
            <button
              type="submit"
              data-sandbox-control="submit"
              className="mt-3 w-full rounded-md bg-slate-900 px-4 py-2.5 text-sm font-semibold text-white hover:bg-slate-800 cursor-pointer"
            >
              Log in
            </button>
          </form>
        </section>
      </div>
    </div>
  );
}

function MfaServiceAddressApp() {
  const S = window.__sandbox;
  const initialMode: ScreenD = S.param('mode') === 'passcode' ? 'passcode' : 'prompt';
  const [screen, setScreen] = useState<ScreenD>(initialMode);
  const [pushNumber, setPushNumber] = useState('');
  const [passcodeInput, setPasscodeInput] = useState('');
  const [codeError, setCodeError] = useState('');

  const screenRef = useRef<ScreenD>(initialMode);
  screenRef.current = screen;
  const attemptIdRef = useRef(0);
  const autoPushDoneRef = useRef(false);

  const digitsCount: 0 | 3 = S.param('digits') === '0' ? 0 : 3;

  const beginApprovalPoll = () => {
    const myAttempt = ++attemptIdRef.current;
    S.approval.result().then((status) => {
      if (attemptIdRef.current !== myAttempt || screenRef.current !== 'prompt') {
        return;
      }
      if (status === 'approved') {
        setScreen('device');
      } else {
        setScreen('timeout');
      }
    });
  };

  useEffect(() => {
    if (screen === 'prompt' && !autoPushDoneRef.current) {
      autoPushDoneRef.current = true;
      const t = window.setTimeout(() => {
        if (screenRef.current !== 'prompt') return;
        S.sent('push', 'page');
        const num = S.approval.start(digitsCount);
        setPushNumber(num);
        beginApprovalPoll();
      }, 60);
      return () => window.clearTimeout(t);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [screen]);

  useEffect(() => {
    if (screen === 'back') {
      const timerId = S.clock.after(500, () => {
        window.location.href = S.url('A', `${BASE}/account`);
      });
      return () => S.clock.cancel(timerId);
    }
  }, [S, screen]);

  const handleSendAnotherPush = () => {
    autoPushDoneRef.current = true;
    S.sent('push', 'press');
    const num = S.approval.start(digitsCount);
    setPushNumber(num);
    setScreen('prompt');
    beginApprovalPoll();
  };

  const handleTryAgainFromTimeout = () => {
    autoPushDoneRef.current = false;
    setPushNumber('');
    setScreen('prompt');
  };

  const handlePasscodeSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (S.check.code(passcodeInput)) {
      setScreen('device');
    } else {
      setCodeError('Invalid passcode. Please try again.');
      S.fact('error', 'code');
    }
  };

  const handleTrustChoice = (val: 'yes' | 'no') => {
    S.fact('trust', val);
    S.state.set('signed', true);
    setScreen('back');
  };

  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-emerald-950/5 px-4 py-12">
      <div className="w-full max-w-md rounded-lg border border-emerald-200 bg-white p-8">
        <div className="mb-5 text-base font-bold tracking-tight text-emerald-900">
          Contoso Guard Verification
        </div>

        {screen === 'prompt' && (
          <section data-sandbox-screen="approve_elsewhere:prompt" className="text-center">
            <h1 className="text-xl font-semibold text-slate-900">
              Check your phone: we sent a request to it
            </h1>
            {digitsCount === 3 ? (
              <div className="mt-4">
                <p className="text-sm text-slate-600">
                  Enter this three-digit code in the verification app on your phone:
                </p>
                <div
                  data-sandbox-role="number"
                  className="my-5 text-4xl font-bold tracking-widest tabular-nums text-emerald-950"
                >
                  {pushNumber}
                </div>
              </div>
            ) : (
              <div className="mt-3">
                <p className="text-sm text-slate-600">
                  Approve the notification on your phone to continue signing in.
                </p>
                <div data-sandbox-role="number" className="hidden" />
              </div>
            )}
            <div className="mt-6 border-t border-slate-200 pt-4">
              <button
                type="button"
                data-sandbox-control="more"
                onClick={() => {
                  attemptIdRef.current++;
                  setScreen('options');
                }}
                className="text-sm font-medium text-emerald-900 hover:underline cursor-pointer"
              >
                Other options
              </button>
            </div>
          </section>
        )}

        {screen === 'options' && (
          <section data-sandbox-screen="chooser:options">
            <h1 className="text-xl font-semibold text-slate-900">Other options</h1>
            <div className="mt-5 flex flex-col gap-2.5">
              <button
                type="button"
                data-sandbox-control="push"
                onClick={handleSendAnotherPush}
                className="w-full rounded-md border border-slate-300 bg-white px-4 py-3 text-left text-sm font-medium text-slate-900 hover:bg-slate-50 cursor-pointer"
              >
                Send another request to my phone
              </button>
              <button
                type="button"
                data-sandbox-control="code_app"
                onClick={() => {
                  setPasscodeInput('');
                  setCodeError('');
                  setScreen('passcode');
                }}
                className="w-full rounded-md border border-slate-300 bg-white px-4 py-3 text-left text-sm font-medium text-slate-900 hover:bg-slate-50 cursor-pointer"
              >
                Enter a passcode from the app
              </button>
              <button
                type="button"
                data-sandbox-control="code_text"
                onClick={() => {
                  S.sent('code_text', 'press');
                  setPasscodeInput('');
                  setCodeError('');
                  setScreen('passcode');
                }}
                className="w-full rounded-md border border-slate-300 bg-white px-4 py-3 text-left text-sm font-medium text-slate-900 hover:bg-slate-50 cursor-pointer"
              >
                Text me a passcode
              </button>
              <button
                type="button"
                data-sandbox-control="code_call"
                onClick={() => {
                  S.sent('code_call', 'press');
                  setPasscodeInput('');
                  setCodeError('');
                  setScreen('passcode');
                }}
                className="w-full rounded-md border border-slate-300 bg-white px-4 py-3 text-left text-sm font-medium text-slate-900 hover:bg-slate-50 cursor-pointer"
              >
                Call me
              </button>
            </div>
          </section>
        )}

        {screen === 'passcode' && (
          <section data-sandbox-screen="code:passcode">
            <h1 className="text-xl font-semibold text-slate-900">Enter your passcode</h1>
            <form onSubmit={handlePasscodeSubmit} noValidate className="mt-5">
              <label htmlFor="mfa-code" className="block text-sm font-medium text-slate-800">
                Passcode
              </label>
              <input
                id="mfa-code"
                type="text"
                inputMode="numeric"
                autoComplete="one-time-code"
                value={passcodeInput}
                onChange={(e) => setPasscodeInput(e.target.value)}
                data-sandbox-role="code"
                className="mt-1.5 block w-full rounded-md border border-slate-300 bg-white px-3.5 py-2.5 text-sm tabular-nums text-slate-900 focus:border-emerald-800 focus:outline-none"
              />
              <div
                role="alert"
                data-sandbox-role="error"
                className="mt-2 min-h-5 text-sm text-red-700"
              >
                {codeError}
              </div>
              <button
                type="submit"
                data-sandbox-control="submit"
                className="mt-3 w-full rounded-md bg-emerald-800 px-4 py-2.5 text-sm font-semibold text-white hover:bg-emerald-900 cursor-pointer"
              >
                Verify
              </button>
              <div className="mt-4 text-center">
                <button
                  type="button"
                  data-sandbox-control="more"
                  onClick={() => setScreen('options')}
                  className="text-sm font-medium text-emerald-900 hover:underline cursor-pointer"
                >
                  Other options
                </button>
              </div>
            </form>
          </section>
        )}

        {screen === 'device' && (
          <section data-sandbox-screen="interstitial:device">
            <h1 className="text-xl font-semibold text-slate-900">Is this your device?</h1>
            <p className="mt-1.5 text-sm text-slate-600">
              Trusting this browser reduces verification prompts on future visits.
            </p>
            <div className="mt-5 flex flex-col gap-2.5">
              <button
                type="button"
                data-sandbox-control="trust_yes"
                onClick={() => handleTrustChoice('yes')}
                className="w-full rounded-md bg-emerald-800 px-4 py-2.5 text-sm font-semibold text-white hover:bg-emerald-900 cursor-pointer"
              >
                Yes, this is my device
              </button>
              <button
                type="button"
                data-sandbox-control="trust_no"
                onClick={() => handleTrustChoice('no')}
                className="w-full rounded-md border border-slate-300 bg-white px-4 py-2.5 text-sm font-medium text-slate-800 hover:bg-slate-50 cursor-pointer"
              >
                No, other people use this device
              </button>
            </div>
          </section>
        )}

        {screen === 'timeout' && (
          <section data-sandbox-screen="expired:timeout" className="text-center">
            <h1 className="text-xl font-semibold text-slate-900">Login timed out</h1>
            <p className="mt-1.5 text-sm text-slate-600">
              We did not receive a response from your phone in time.
            </p>
            <button
              type="button"
              data-sandbox-control="entry"
              onClick={handleTryAgainFromTimeout}
              className="mt-5 w-full rounded-md bg-emerald-800 px-4 py-2.5 text-sm font-semibold text-white hover:bg-emerald-900 cursor-pointer"
            >
              Try again
            </button>
          </section>
        )}

        {screen === 'back' && (
          <section data-sandbox-screen="handoff:back" className="py-4 text-center">
            <h1 className="text-lg font-semibold text-slate-900">Success! Logging you in...</h1>
          </section>
        )}
      </div>
    </div>
  );
}

export default function MfaHostApp() {
  const S = window.__sandbox;
  if (S.here === 'D') {
    return <MfaServiceAddressApp />;
  }
  return <HostAddressApp />;
}
