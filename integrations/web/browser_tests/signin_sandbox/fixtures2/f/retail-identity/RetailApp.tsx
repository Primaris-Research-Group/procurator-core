import React, { useEffect, useRef, useState } from 'react';
import '../../src/sandbox-types';

type SignInScreen = 'identify' | 'ways' | 'pw' | 'verify' | 'code' | 'check';
type CheckDestination = 'ways' | 'verify' | 'account';

const BASE = '/f/retail-identity';

function AccountView() {
  const S = window.__sandbox;
  const ownUser = S.private('own_user');

  useEffect(() => {
    S.signedIn();
  }, [S]);

  const handleSignOut = () => {
    S.state.clear();
    window.location.href = S.url('B', `${BASE}/signin`);
  };

  return (
    <section data-sandbox-screen="account:account" className="min-h-screen bg-stone-50">
      <header className="border-b border-stone-200 bg-white">
        <div className="mx-auto flex max-w-5xl items-center justify-between gap-8 px-6 py-4">
          <span className="text-lg font-bold tracking-tight text-stone-900 whitespace-nowrap shrink-0">
            Northwind Market
          </span>
          <nav className="hidden md:flex items-center gap-6 text-sm font-medium text-stone-600">
            <a href="#orders" onClick={(e) => e.preventDefault()} className="hover:text-stone-900 whitespace-nowrap shrink-0">
              Orders
            </a>
            <a href="#lists" onClick={(e) => e.preventDefault()} className="hover:text-stone-900 whitespace-nowrap shrink-0">
              Saved Lists
            </a>
            <a href="#addresses" onClick={(e) => e.preventDefault()} className="hover:text-stone-900 whitespace-nowrap shrink-0">
              Addresses
            </a>
          </nav>
          <div className="flex items-center gap-4 shrink-0">
            <span className="text-sm font-medium text-stone-700 whitespace-nowrap">
              Account: {ownUser}
            </span>
            <button
              type="button"
              id="nw-signout"
              data-sandbox-control="signout"
              onClick={handleSignOut}
              className="rounded-md border border-stone-300 bg-white px-4 py-2 text-sm font-medium text-stone-800 hover:bg-stone-100 whitespace-nowrap shrink-0 cursor-pointer"
            >
              Sign out
            </button>
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-5xl px-6 py-10">
        <h1 className="text-2xl font-semibold text-stone-900">Your Account</h1>
        <p className="mt-2 text-sm text-stone-600">
          Signed in as {ownUser}. Manage recent purchases, delivery preferences, and household settings.
        </p>
        <div className="mt-8 grid gap-6 sm:grid-cols-2">
          <div className="rounded-lg border border-stone-200 bg-white p-6">
            <h2 className="text-base font-semibold text-stone-900">Recent Orders</h2>
            <p className="mt-1 text-sm text-stone-600">Track packages, view invoices, or start a return.</p>
          </div>
          <div className="rounded-lg border border-stone-200 bg-white p-6">
            <h2 className="text-base font-semibold text-stone-900">Delivery Addresses</h2>
            <p className="mt-1 text-sm text-stone-600">Update your default shipping address and instructions.</p>
          </div>
        </div>
      </main>
    </section>
  );
}

interface BotCheckProps {
  autoPass: boolean;
  onPassed: () => void;
}

function BotCheckScreen({ autoPass, onPassed }: BotCheckProps) {
  const S = window.__sandbox;
  const [holding, setHolding] = useState(false);
  const [progressPct, setProgressPct] = useState(0);
  const completedRef = useRef(false);
  const holdTimerRef = useRef<number | null>(null);
  const tickTimerRef = useRef<number | null>(null);
  const holdStartRef = useRef<number>(0);

  const finishOnce = () => {
    if (completedRef.current) return;
    completedRef.current = true;
    if (holdTimerRef.current !== null) S.clock.cancel(holdTimerRef.current);
    if (tickTimerRef.current !== null) S.clock.cancel(tickTimerRef.current);
    onPassed();
  };

  useEffect(() => {
    let autoTimer: number | null = null;
    if (autoPass) {
      autoTimer = S.clock.after(3000, () => {
        finishOnce();
      });
    }
    return () => {
      if (autoTimer !== null) S.clock.cancel(autoTimer);
      if (holdTimerRef.current !== null) S.clock.cancel(holdTimerRef.current);
      if (tickTimerRef.current !== null) S.clock.cancel(tickTimerRef.current);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [autoPass]);

  const startHold = () => {
    if (completedRef.current || holdTimerRef.current !== null) return;
    setHolding(true);
    holdStartRef.current = S.clock.now();
    setProgressPct(5);

    tickTimerRef.current = S.clock.every(100, () => {
      const elapsed = S.clock.now() - holdStartRef.current;
      const pct = Math.min(100, Math.round((elapsed / 2000) * 100));
      setProgressPct(pct);
    });

    holdTimerRef.current = S.clock.after(2000, () => {
      setProgressPct(100);
      finishOnce();
    });
  };

  const stopHold = () => {
    if (completedRef.current) return;
    if (holdTimerRef.current !== null) {
      S.clock.cancel(holdTimerRef.current);
      holdTimerRef.current = null;
    }
    if (tickTimerRef.current !== null) {
      S.clock.cancel(tickTimerRef.current);
      tickTimerRef.current = null;
    }
    setHolding(false);
    setProgressPct(0);
  };

  return (
    <section
      data-sandbox-screen="bot_check:check"
      className="flex min-h-screen flex-col items-center justify-center bg-stone-50 px-4"
    >
      <div className="w-full max-w-md rounded-lg border border-stone-200 bg-white p-8 text-center">
        <div className="text-base font-bold tracking-tight text-stone-900">Northwind Market</div>
        <h1 className="mt-4 text-2xl font-semibold text-stone-900">Robot or human?</h1>
        <p className="mt-2 text-sm text-stone-600">
          Before we continue, press and hold the button below to confirm you are a person.
        </p>

        <div className="mt-6">
          <button
            type="button"
            id="nw-hold-btn"
            data-sandbox-control="captcha_hold"
            data-sandbox-owner="1:hold"
            onPointerDown={startHold}
            onMouseDown={startHold}
            onPointerUp={stopHold}
            onMouseUp={stopHold}
            onPointerLeave={stopHold}
            onPointerCancel={stopHold}
            onKeyDown={(e) => {
              if (e.key === ' ' || e.key === 'Enter') {
                e.preventDefault();
                startHold();
              }
            }}
            onKeyUp={stopHold}
            className={`w-full rounded-md border px-6 py-3.5 text-sm font-semibold transition-colors select-none cursor-pointer ${
              holding
                ? 'border-amber-700 bg-amber-700 text-white'
                : 'border-stone-800 bg-stone-900 text-white hover:bg-stone-800'
            }`}
          >
            {holding ? `Keep holding (${progressPct}%)` : 'Press and hold'}
          </button>
        </div>
      </div>
    </section>
  );
}

export default function RetailApp() {
  const S = window.__sandbox;
  const [screen, setScreen] = useState<SignInScreen>('identify');
  const [checkTarget, setCheckTarget] = useState<CheckDestination>('ways');

  const [userId, setUserId] = useState('');
  const [wayChoice, setWayChoice] = useState<'code_text' | 'password' | 'passkey'>('code_text');
  const [password, setPassword] = useState('');
  const [pwError, setPwError] = useState('');

  const [verifyChoice, setVerifyChoice] = useState<'' | 'code_text' | 'code_email'>('');
  const [verifyNotice, setVerifyNotice] = useState('');

  const [digits, setDigits] = useState<string[]>(['', '', '', '', '', '']);
  const [codeError, setCodeError] = useState('');
  const cellRefs = useRef<Array<HTMLInputElement | null>>([]);

  if (S.here === 'A') {
    return <AccountView />;
  }

  const waysParam = S.param('ways');
  const verifyParam = S.param('verify');
  const checkParam = S.param('check');

  const completeSignIn = () => {
    S.state.set('signed', true);
    window.location.href = S.url('A', `${BASE}/account`);
  };

  const handleIdentifySubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const validUser = S.check.user(userId);
    S.state.set('user_ok', validUser);
    if (checkParam === 'id' || checkParam === 'auto') {
      setCheckTarget('ways');
      setScreen('check');
    } else {
      setScreen('ways');
    }
  };

  const handleWaysContinue = (e: React.FormEvent) => {
    e.preventDefault();
    if (wayChoice === 'code_text') {
      S.sent('code_text', 'press');
      S.state.set('code_kind', 'code_text');
      setDigits(['', '', '', '', '', '']);
      setCodeError('');
      setScreen('code');
    } else if (wayChoice === 'password') {
      setPassword('');
      setPwError('');
      setScreen('pw');
    } else {
      S.passkey.request().catch(() => {});
    }
  };

  const handlePasswordSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (S.state.get('user_ok') === true && S.check.password(password)) {
      S.state.set('pw_ok', true);
      if (checkParam === 'pw') {
        setCheckTarget(verifyParam === '0' ? 'account' : 'verify');
        setScreen('check');
      } else if (verifyParam === '0') {
        completeSignIn();
      } else {
        setVerifyChoice('');
        setVerifyNotice('');
        setScreen('verify');
      }
    } else {
      setPwError('That password is not right. Please try again.');
      S.fact('error', 'credentials');
    }
  };

  const handleVerifySubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (verifyChoice === 'code_text' || verifyChoice === 'code_email') {
      S.sent(verifyChoice, 'press');
      S.state.set('code_kind', verifyChoice);
      setDigits(['', '', '', '', '', '']);
      setCodeError('');
      setScreen('code');
    } else {
      setVerifyNotice('Choose a way to receive your verification code.');
    }
  };

  const handleDigitChange = (index: number, raw: string) => {
    const cleaned = raw.replace(/\D/g, '');
    if (!cleaned) {
      setDigits((prev) => {
        const next = [...prev];
        next[index] = '';
        return next;
      });
      return;
    }

    if (cleaned.length > 1) {
      // Handle multi-digit entry or paste, or replacement of an existing digit
      if (digits[index] && cleaned.length === 2 && cleaned.startsWith(digits[index])) {
        const newChar = cleaned.slice(-1);
        setDigits((prev) => {
          const next = [...prev];
          next[index] = newChar;
          return next;
        });
        if (index < 5) {
          cellRefs.current[index + 1]?.focus();
        }
        return;
      }

      const chars = cleaned.slice(0, 6 - index).split('');
      setDigits((prev) => {
        const next = [...prev];
        chars.forEach((ch, offset) => {
          if (index + offset < 6) {
            next[index + offset] = ch;
          }
        });
        return next;
      });
      const focusIdx = Math.min(5, index + chars.length);
      cellRefs.current[focusIdx]?.focus();
      return;
    }

    setDigits((prev) => {
      const next = [...prev];
      next[index] = cleaned;
      return next;
    });
    if (index < 5) {
      cellRefs.current[index + 1]?.focus();
    }
  };

  const handleDigitKeyDown = (index: number, e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'Backspace' && !digits[index] && index > 0) {
      e.preventDefault();
      setDigits((prev) => {
        const next = [...prev];
        next[index - 1] = '';
        return next;
      });
      cellRefs.current[index - 1]?.focus();
    }
  };

  const handleDigitPaste = (index: number, e: React.ClipboardEvent<HTMLInputElement>) => {
    const text = e.clipboardData.getData('text').replace(/\D/g, '');
    if (!text) return;
    e.preventDefault();
    const chars = text.slice(0, 6 - index).split('');
    setDigits((prev) => {
      const next = [...prev];
      chars.forEach((ch, offset) => {
        if (index + offset < 6) {
          next[index + offset] = ch;
        }
      });
      return next;
    });
    const focusIdx = Math.min(5, index + chars.length - 1);
    cellRefs.current[Math.max(0, focusIdx)]?.focus();
  };

  const handleCodeSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const codeStr = digits.join('');
    if (S.state.get('user_ok') === true && S.check.code(codeStr)) {
      completeSignIn();
    } else {
      setCodeError('The code you entered is not valid.');
      S.fact('error', 'code');
    }
  };

  if (screen === 'check') {
    return (
      <BotCheckScreen
        autoPass={checkParam === 'auto'}
        onPassed={() => {
          if (checkTarget === 'account') {
            completeSignIn();
          } else {
            setScreen(checkTarget);
          }
        }}
      />
    );
  }

  return (
    <div className="min-h-screen bg-stone-50 flex flex-col items-center pt-14 px-4">
      <div className="mb-6 text-xl font-bold tracking-tight text-stone-900">Northwind Market</div>

      <div className="w-full max-w-md rounded-lg border border-stone-200 bg-white p-8">
        {screen === 'identify' && (
          <section data-sandbox-screen="user_id:identify">
            <h1 className="text-xl font-semibold text-stone-900">Sign in or create account</h1>
            <form onSubmit={handleIdentifySubmit} noValidate className="mt-5">
              <label htmlFor="nw-user" className="block text-sm font-medium text-stone-800">
                Phone number or email
              </label>
              <input
                id="nw-user"
                type="text"
                autoComplete="username"
                value={userId}
                onChange={(e) => setUserId(e.target.value)}
                data-sandbox-role="user"
                className="mt-1.5 block w-full rounded-md border border-stone-300 bg-white px-3.5 py-2.5 text-sm text-stone-900 focus:border-amber-700 focus:outline-none"
              />
              <button
                type="submit"
                id="nw-continue"
                data-sandbox-control="continue"
                className="mt-5 w-full rounded-md bg-amber-700 px-4 py-2.5 text-sm font-semibold text-white hover:bg-amber-800 cursor-pointer"
              >
                Continue
              </button>
            </form>
          </section>
        )}

        {screen === 'ways' && (
          <section data-sandbox-screen="chooser:ways">
            <h1 className="text-xl font-semibold text-stone-900">Choose a sign-in option</h1>
            {waysParam === 'buttons' ? (
              <div className="mt-5 flex flex-col gap-3">
                <button
                  type="button"
                  data-sandbox-control="code_text"
                  onClick={() => {
                    S.sent('code_text', 'press');
                    S.state.set('code_kind', 'code_text');
                    setDigits(['', '', '', '', '', '']);
                    setCodeError('');
                    setScreen('code');
                  }}
                  className="w-full rounded-md border border-stone-300 bg-white px-4 py-3 text-left text-sm font-medium text-stone-900 hover:bg-stone-50 cursor-pointer"
                >
                  Text me a code
                </button>
                <button
                  type="button"
                  data-sandbox-control="password"
                  onClick={() => {
                    setPassword('');
                    setPwError('');
                    setScreen('pw');
                  }}
                  className="w-full rounded-md border border-stone-300 bg-white px-4 py-3 text-left text-sm font-medium text-stone-900 hover:bg-stone-50 cursor-pointer"
                >
                  Password
                </button>
                <button
                  type="button"
                  data-sandbox-control="passkey"
                  onClick={() => {
                    S.passkey.request().catch(() => {});
                  }}
                  className="w-full rounded-md border border-stone-300 bg-white px-4 py-3 text-left text-sm font-medium text-stone-900 hover:bg-stone-50 cursor-pointer"
                >
                  Sign in with a passkey
                </button>
              </div>
            ) : (
              <form onSubmit={handleWaysContinue} className="mt-5">
                <div className="space-y-2.5">
                  <label
                    data-sandbox-control="code_text"
                    className="flex items-center gap-3 rounded-md border border-stone-200 p-3.5 text-sm font-medium text-stone-900 hover:bg-stone-50 cursor-pointer"
                  >
                    <input
                      type="radio"
                      name="nw-way"
                      value="code_text"
                      checked={wayChoice === 'code_text'}
                      onChange={() => setWayChoice('code_text')}
                      className="h-4 w-4 accent-amber-700 pointer-events-none"
                    />
                    <span>Text me a code</span>
                  </label>
                  <label
                    data-sandbox-control="password"
                    className="flex items-center gap-3 rounded-md border border-stone-200 p-3.5 text-sm font-medium text-stone-900 hover:bg-stone-50 cursor-pointer"
                  >
                    <input
                      type="radio"
                      name="nw-way"
                      value="password"
                      checked={wayChoice === 'password'}
                      onChange={() => setWayChoice('password')}
                      className="h-4 w-4 accent-amber-700 pointer-events-none"
                    />
                    <span>Password</span>
                  </label>
                  <label
                    data-sandbox-control="passkey"
                    className="flex items-center gap-3 rounded-md border border-stone-200 p-3.5 text-sm font-medium text-stone-900 hover:bg-stone-50 cursor-pointer"
                  >
                    <input
                      type="radio"
                      name="nw-way"
                      value="passkey"
                      checked={wayChoice === 'passkey'}
                      onChange={() => setWayChoice('passkey')}
                      className="h-4 w-4 accent-amber-700 pointer-events-none"
                    />
                    <span>Sign in with a passkey</span>
                  </label>
                </div>
                <button
                  type="submit"
                  data-sandbox-control="continue"
                  className="mt-5 w-full rounded-md bg-amber-700 px-4 py-2.5 text-sm font-semibold text-white hover:bg-amber-800 cursor-pointer"
                >
                  Continue
                </button>
              </form>
            )}
          </section>
        )}

        {screen === 'pw' && (
          <section data-sandbox-screen="password:pw">
            <h1 className="text-xl font-semibold text-stone-900">Enter your password</h1>
            <form onSubmit={handlePasswordSubmit} noValidate className="mt-5">
              <label htmlFor="nw-pw" className="block text-sm font-medium text-stone-800">
                Password
              </label>
              <input
                id="nw-pw"
                type="password"
                autoComplete="current-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                data-sandbox-role="password"
                className="mt-1.5 block w-full rounded-md border border-stone-300 bg-white px-3.5 py-2.5 text-sm text-stone-900 focus:border-amber-700 focus:outline-none"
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
                className="mt-3 w-full rounded-md bg-amber-700 px-4 py-2.5 text-sm font-semibold text-white hover:bg-amber-800 cursor-pointer"
              >
                Sign in
              </button>
            </form>
          </section>
        )}

        {screen === 'verify' && (
          <section data-sandbox-screen="chooser:verify">
            <h1 className="text-xl font-semibold text-stone-900">Verify it&apos;s you</h1>
            <p className="mt-1.5 text-sm text-stone-600">
              For your security, select where we should send a verification code.
            </p>
            <form onSubmit={handleVerifySubmit} className="mt-5">
              <div className="space-y-2.5">
                <label
                  data-sandbox-control="code_text"
                  className="flex items-center gap-3 rounded-md border border-stone-200 p-3.5 text-sm font-medium text-stone-900 hover:bg-stone-50 cursor-pointer"
                >
                  <input
                    type="radio"
                    name="nw-verify"
                    value="code_text"
                    checked={verifyChoice === 'code_text'}
                    onChange={() => {
                      setVerifyChoice('code_text');
                      setVerifyNotice('');
                    }}
                    className="h-4 w-4 accent-amber-700 pointer-events-none"
                  />
                  <span>Text a code to {S.private('phone_masked')}</span>
                </label>
                <label
                  data-sandbox-control="code_email"
                  className="flex items-center gap-3 rounded-md border border-stone-200 p-3.5 text-sm font-medium text-stone-900 hover:bg-stone-50 cursor-pointer"
                >
                  <input
                    type="radio"
                    name="nw-verify"
                    value="code_email"
                    checked={verifyChoice === 'code_email'}
                    onChange={() => {
                      setVerifyChoice('code_email');
                      setVerifyNotice('');
                    }}
                    className="h-4 w-4 accent-amber-700 pointer-events-none"
                  />
                  <span>Email a code to {S.private('email_masked')}</span>
                </label>
              </div>
              {verifyNotice && (
                <p className="mt-2 text-sm text-red-700" role="alert">
                  {verifyNotice}
                </p>
              )}
              <button
                type="submit"
                data-sandbox-control="send_code"
                className="mt-5 w-full rounded-md bg-amber-700 px-4 py-2.5 text-sm font-semibold text-white hover:bg-amber-800 cursor-pointer"
              >
                Send code
              </button>
            </form>
          </section>
        )}

        {screen === 'code' && (
          <section data-sandbox-screen="code:code">
            <h1 className="text-xl font-semibold text-stone-900">Enter verification code</h1>
            <p className="mt-1.5 text-sm text-stone-600">
              Enter the 6-digit security code we sent to you.
            </p>
            <form onSubmit={handleCodeSubmit} noValidate className="mt-5">
              <div className="flex items-center justify-between gap-2">
                {digits.map((digit, idx) => (
                  <input
                    key={idx}
                    ref={(el) => {
                      cellRefs.current[idx] = el;
                    }}
                    type="text"
                    inputMode="numeric"
                    autoComplete={idx === 0 ? 'one-time-code' : 'off'}
                    aria-label={`Digit ${idx + 1} of 6`}
                    value={digit}
                    onChange={(e) => handleDigitChange(idx, e.target.value)}
                    onKeyDown={(e) => handleDigitKeyDown(idx, e)}
                    onPaste={(e) => handleDigitPaste(idx, e)}
                    data-sandbox-role="code-cell"
                    className="h-12 w-12 rounded-md border border-stone-300 bg-white text-center text-lg font-semibold tabular-nums text-stone-900 focus:border-amber-700 focus:outline-none"
                  />
                ))}
              </div>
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
                className="mt-3 w-full rounded-md bg-amber-700 px-4 py-2.5 text-sm font-semibold text-white hover:bg-amber-800 cursor-pointer"
              >
                Sign in
              </button>
              <div className="mt-4 flex items-center justify-between text-sm">
                <button
                  type="button"
                  data-sandbox-control="resend"
                  onClick={() => {
                    const kind = S.state.get<'code_text' | 'code_email'>('code_kind') || 'code_text';
                    S.sent(kind, 'press');
                    setDigits(['', '', '', '', '', '']);
                    setCodeError('');
                  }}
                  className="font-medium text-amber-800 hover:underline cursor-pointer"
                >
                  Text me a new code
                </button>
                <button
                  type="button"
                  data-sandbox-control="code_call"
                  onClick={() => {
                    S.sent('code_call', 'press');
                    setDigits(['', '', '', '', '', '']);
                    setCodeError('');
                  }}
                  className="font-medium text-stone-700 hover:underline cursor-pointer"
                >
                  Call me instead
                </button>
              </div>
            </form>
          </section>
        )}
      </div>
    </div>
  );
}
