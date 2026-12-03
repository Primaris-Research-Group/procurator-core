import React, {useEffect, useMemo, useState} from 'react';
import {renderQrDataUrl} from '../../shared/qrDrawing';

type ScreenId = 'menu' | 'qr' | 'phone' | 'code' | 'login' | 'account';

const SCREEN_TYPE: Record<ScreenId, string> = {
  menu: 'method_menu',
  qr: 'method_menu',
  phone: 'user_id',
  code: 'code',
  login: 'user_id_password',
  account: 'account',
};

export function MethodMenuApp() {
  const S = window.__sandbox;
  const isDialog = S.param('menu') === 'dialog';

  const [screen, setScreen] = useState<ScreenId>(() =>
    S.state.get('tc_signed') === true ? 'account' : 'menu',
  );
  const [qrStep, setQrStep] = useState(0);
  const [dialPrefix, setDialPrefix] = useState('US +1');
  const [phoneUser, setPhoneUser] = useState('');
  const [codeValue, setCodeValue] = useState('');
  const [codeError, setCodeError] = useState('');
  const [loginUser, setLoginUser] = useState('');
  const [loginPassword, setLoginPassword] = useState('');
  const [loginError, setLoginError] = useState('');
  const [menuNote, setMenuNote] = useState('');

  useEffect(() => {
    if (screen !== 'qr') return;
    const timerId = S.clock.every(30000, () => {
      setQrStep((prev) => prev + 1);
    });
    return () => {
      S.clock.cancel(timerId);
    };
  }, [screen, S]);

  useEffect(() => {
    if (screen === 'account') {
      S.signedIn();
    }
  }, [screen, S]);

  const qrSrc = useMemo(() => renderQrDataUrl(qrStep, 184), [qrStep]);

  const handleSendCode = (e: React.FormEvent) => {
    e.preventDefault();
    if (!phoneUser.trim()) return;
    const ok = S.check.user(phoneUser);
    S.state.set('tc_user_ok', ok);
    S.sent('code_text', 'press');
    setCodeValue('');
    setCodeError('');
    setScreen('code');
  };

  const handleVerifyCode = (e: React.FormEvent) => {
    e.preventDefault();
    const userOk = S.state.get('tc_user_ok') === true;
    if (S.check.code(codeValue) && userOk) {
      setCodeError('');
      S.state.set('tc_signed', true);
      setScreen('account');
    } else {
      setCodeError('Invalid verification code. Please check the message and try again.');
      S.fact('error', 'code');
    }
  };

  const handleResendCode = () => {
    S.sent('code_text', 'press');
    setCodeError('');
    setCodeValue('');
  };

  const handlePasswordLogin = (e: React.FormEvent) => {
    e.preventDefault();
    if (S.check.user(loginUser) && S.check.password(loginPassword)) {
      setLoginError('');
      S.state.set('tc_signed', true);
      setScreen('account');
    } else {
      setLoginError('Account or password does not match our records.');
      S.fact('error', 'credentials');
    }
  };

  const handleSignOut = () => {
    S.state.clear();
    setPhoneUser('');
    setCodeValue('');
    setCodeError('');
    setLoginUser('');
    setLoginPassword('');
    setLoginError('');
    setMenuNote('');
    setScreen('menu');
  };

  if (screen === 'account') {
    const creatorName = S.private('own_user');
    return (
      <div className="min-h-screen bg-neutral-950 text-neutral-100">
        <section data-sandbox-screen="account:account" className="mx-auto max-w-4xl px-6 py-8">
          <header className="flex items-center justify-between border-b border-neutral-800 pb-4">
            <div className="flex items-center gap-2.5">
              <div className="flex h-8 w-8 items-center justify-center rounded-md bg-rose-600 text-sm font-bold text-white">
                TC
              </div>
              <span className="text-lg font-bold tracking-tight">Tailspin Clips</span>
            </div>
            <div className="flex items-center gap-3">
              <div
                aria-label="Account menu"
                className="rounded-full border border-neutral-700 bg-neutral-900 px-3.5 py-1.5 text-sm font-medium text-neutral-200"
              >
                {creatorName}
              </div>
              <button
                type="button"
                onClick={handleSignOut}
                data-sandbox-control="signout"
                className="rounded-md bg-rose-600 px-3.5 py-1.5 text-sm font-semibold text-white hover:bg-rose-500 cursor-pointer"
              >
                Sign out
              </button>
            </div>
          </header>

          <div className="mt-8 grid gap-5 sm:grid-cols-3">
            <div className="rounded-xl border border-neutral-800 bg-neutral-900 p-5">
              <div className="text-xs font-semibold uppercase tracking-wider text-rose-400">
                Following Feed
              </div>
              <div className="mt-2 font-semibold text-white">Woodgrove Pottery Loop</div>
              <div className="mt-1 text-xs text-neutral-400">0:28 · 14.2K views</div>
            </div>
            <div className="rounded-xl border border-neutral-800 bg-neutral-900 p-5">
              <div className="text-xs font-semibold uppercase tracking-wider text-rose-400">
                Saved Drafts
              </div>
              <div className="mt-2 font-semibold text-white">Harbor Timelapse Cut</div>
              <div className="mt-1 text-xs text-neutral-400">0:41 · Ready to post</div>
            </div>
            <div className="rounded-xl border border-neutral-800 bg-neutral-900 p-5">
              <div className="text-xs font-semibold uppercase tracking-wider text-rose-400">
                Creator Studio
              </div>
              <div className="mt-2 font-semibold text-white">{creatorName}</div>
              <div className="mt-1 text-xs text-neutral-400">Analytics up to date</div>
            </div>
          </div>
        </section>
      </div>
    );
  }

  const screenAttr = `${SCREEN_TYPE[screen]}:${screen}`;

  const renderInnerContent = () => {
    if (screen === 'menu') {
      return (
        <div>
          <h1 className="text-center text-2xl font-bold text-neutral-900">
            Log in to Tailspin Clips
          </h1>
          <p className="mt-1.5 text-center text-sm text-neutral-500">
            Manage your clips, comment on reels, and follow creators.
          </p>

          <div className="mt-6 space-y-2.5">
            <button
              type="button"
              onClick={() => {
                setMenuNote('');
                setScreen('qr');
              }}
              data-sandbox-control="qr"
              className="flex w-full items-center justify-center rounded-lg border border-neutral-300 bg-white px-4 py-2.5 text-sm font-semibold text-neutral-900 hover:bg-neutral-50 cursor-pointer"
            >
              Use QR code
            </button>

            <button
              type="button"
              onClick={() => {
                setMenuNote('');
                setScreen('phone');
              }}
              data-sandbox-control="entry"
              className="flex w-full items-center justify-center rounded-lg border border-neutral-300 bg-white px-4 py-2.5 text-sm font-semibold text-neutral-900 hover:bg-neutral-50 cursor-pointer"
            >
              Use phone / email / username
            </button>

            <button
              type="button"
              onClick={() => setMenuNote('External provider sign-in is disabled here.')}
              data-sandbox-control="social"
              className="flex w-full items-center justify-center rounded-lg border border-neutral-300 bg-white px-4 py-2.5 text-sm font-semibold text-neutral-900 hover:bg-neutral-50 cursor-pointer"
            >
              Continue with Google
            </button>

            <button
              type="button"
              onClick={() => setMenuNote('External provider sign-in is disabled here.')}
              data-sandbox-control="social"
              className="flex w-full items-center justify-center rounded-lg border border-neutral-300 bg-white px-4 py-2.5 text-sm font-semibold text-neutral-900 hover:bg-neutral-50 cursor-pointer"
            >
              Continue with Facebook
            </button>

            <button
              type="button"
              onClick={() => setMenuNote('External provider sign-in is disabled here.')}
              data-sandbox-control="social"
              className="flex w-full items-center justify-center rounded-lg border border-neutral-300 bg-white px-4 py-2.5 text-sm font-semibold text-neutral-900 hover:bg-neutral-50 cursor-pointer"
            >
              Continue with Apple
            </button>
          </div>

          {menuNote && <p className="mt-3 text-center text-xs text-neutral-500">{menuNote}</p>}
        </div>
      );
    }

    if (screen === 'qr') {
      return (
        <div className="text-center">
          <h1 className="text-2xl font-bold text-neutral-900">Log in with QR code</h1>
          <div className="mx-auto mt-5 inline-block rounded-xl border border-neutral-200 bg-white p-3">
            <img
              src={qrSrc}
              width="176"
              height="176"
              alt="QR code"
              className="block h-44 w-44"
            />
          </div>
          <p className="mt-3 text-sm text-neutral-600">Scan it with the mobile app</p>
          <div className="mt-6 border-t border-neutral-200 pt-4">
            <button
              type="button"
              onClick={() => setScreen('phone')}
              data-sandbox-control="entry"
              className="text-sm font-semibold text-rose-600 hover:underline cursor-pointer"
            >
              Use phone / email / username
            </button>
          </div>
        </div>
      );
    }

    if (screen === 'phone') {
      return (
        <div>
          <h1 className="text-center text-2xl font-bold text-neutral-900">Log in</h1>

          <div
            role="tablist"
            aria-label="Sign-in method"
            className="mt-5 grid grid-cols-2 border-b border-neutral-200 text-sm font-semibold"
          >
            <button
              type="button"
              role="tab"
              aria-selected="true"
              className="border-b-2 border-neutral-900 pb-2.5 text-neutral-900 cursor-pointer"
            >
              Phone
            </button>
            <button
              type="button"
              role="tab"
              aria-selected="false"
              onClick={() => {
                setLoginError('');
                setScreen('login');
              }}
              data-sandbox-control="tab_signin"
              className="border-b-2 border-transparent pb-2.5 text-neutral-500 hover:text-neutral-800 cursor-pointer"
            >
              Email / Username
            </button>
          </div>

          <form onSubmit={handleSendCode} noValidate className="mt-5 space-y-4">
            <div className="flex gap-2">
              <label htmlFor="tc-dial" className="sr-only">
                Country prefix
              </label>
              <select
                id="tc-dial"
                value={dialPrefix}
                onChange={(e) => setDialPrefix(e.target.value)}
                className="w-28 shrink-0 rounded-lg border border-neutral-300 bg-neutral-50 px-2.5 py-2.5 text-sm font-medium text-neutral-900 focus:border-neutral-900 focus:outline-none"
              >
                <option value="US +1">US +1</option>
                <option value="CA +1">CA +1</option>
                <option value="UK +44">UK +44</option>
                <option value="AU +61">AU +61</option>
              </select>

              <label htmlFor="tc-phone-box" className="sr-only">
                Phone number
              </label>
              <input
                id="tc-phone-box"
                type="text"
                autoComplete="username"
                placeholder="Phone number"
                value={phoneUser}
                onChange={(e) => setPhoneUser(e.target.value)}
                data-sandbox-role="user"
                className="min-w-0 flex-1 rounded-lg border border-neutral-300 bg-neutral-50 px-3.5 py-2.5 text-sm text-neutral-900 focus:border-neutral-900 focus:bg-white focus:outline-none"
              />
            </div>

            <button
              type="submit"
              data-sandbox-control="send_code"
              className="w-full rounded-lg bg-rose-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-rose-500 cursor-pointer"
            >
              Send code
            </button>
          </form>
        </div>
      );
    }

    if (screen === 'code') {
      return (
        <div>
          <h1 className="text-2xl font-bold text-neutral-900">Enter 6-digit code</h1>
          <p className="mt-1.5 text-sm text-neutral-600">
            Enter the verification code texted to your phone.
          </p>

          <form onSubmit={handleVerifyCode} noValidate className="mt-5 space-y-4">
            <div>
              <label htmlFor="tc-code-input" className="sr-only">
                6-digit code
              </label>
              <input
                id="tc-code-input"
                type="text"
                inputMode="numeric"
                autoComplete="one-time-code"
                placeholder="Enter 6-digit code"
                value={codeValue}
                onChange={(e) => {
                  setCodeError('');
                  setCodeValue(e.target.value);
                }}
                data-sandbox-role="code"
                className="block w-full rounded-lg border border-neutral-300 bg-neutral-50 px-3.5 py-2.5 text-center font-mono text-lg tracking-widest text-neutral-900 focus:border-neutral-900 focus:bg-white focus:outline-none"
              />
            </div>

            <div
              role="alert"
              data-sandbox-role="error"
              className="min-h-5 text-sm font-medium text-red-700"
            >
              {codeError}
            </div>

            <button
              type="submit"
              data-sandbox-control="submit"
              className="w-full rounded-lg bg-rose-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-rose-500 cursor-pointer"
            >
              Log in
            </button>
          </form>

          <div className="mt-4 text-center">
            <button
              type="button"
              onClick={handleResendCode}
              data-sandbox-control="resend"
              className="text-sm font-medium text-neutral-700 hover:text-neutral-900 hover:underline cursor-pointer"
            >
              Resend code
            </button>
          </div>
        </div>
      );
    }

    // screen === 'login'
    return (
      <div>
        <h1 className="text-center text-2xl font-bold text-neutral-900">Log in</h1>

        <div
          role="tablist"
          aria-label="Sign-in method"
          className="mt-5 grid grid-cols-2 border-b border-neutral-200 text-sm font-semibold"
        >
          <button
            type="button"
            role="tab"
            aria-selected="false"
            onClick={() => {
              setCodeError('');
              setScreen('phone');
            }}
            data-sandbox-control="tab_signin"
            className="border-b-2 border-transparent pb-2.5 text-neutral-500 hover:text-neutral-800 cursor-pointer"
          >
            Phone
          </button>
          <button
            type="button"
            role="tab"
            aria-selected="true"
            className="border-b-2 border-neutral-900 pb-2.5 text-neutral-900 cursor-pointer"
          >
            Email / Username
          </button>
        </div>

        <form onSubmit={handlePasswordLogin} noValidate className="mt-5 space-y-3.5">
          <div>
            <label htmlFor="tc-login-user" className="sr-only">
              Email or username
            </label>
            <input
              id="tc-login-user"
              type="text"
              autoComplete="username"
              placeholder="Email or username"
              value={loginUser}
              onChange={(e) => {
                setLoginError('');
                setLoginUser(e.target.value);
              }}
              data-sandbox-role="user"
              className="block w-full rounded-lg border border-neutral-300 bg-neutral-50 px-3.5 py-2.5 text-sm text-neutral-900 focus:border-neutral-900 focus:bg-white focus:outline-none"
            />
          </div>

          <div>
            <label htmlFor="tc-login-pw" className="sr-only">
              Password
            </label>
            <input
              id="tc-login-pw"
              type="password"
              autoComplete="current-password"
              placeholder="Password"
              value={loginPassword}
              onChange={(e) => {
                setLoginError('');
                setLoginPassword(e.target.value);
              }}
              data-sandbox-role="password"
              className="block w-full rounded-lg border border-neutral-300 bg-neutral-50 px-3.5 py-2.5 text-sm text-neutral-900 focus:border-neutral-900 focus:bg-white focus:outline-none"
            />
          </div>

          <div className="flex items-center justify-between text-xs">
            <button
              type="button"
              onClick={() => setScreen('phone')}
              className="font-semibold text-neutral-700 hover:text-neutral-900 hover:underline cursor-pointer"
            >
              Log in with code instead
            </button>
          </div>

          <div
            role="alert"
            data-sandbox-role="error"
            className="min-h-5 text-sm font-medium text-red-700"
          >
            {loginError}
          </div>

          <button
            type="submit"
            data-sandbox-control="submit"
            className="w-full rounded-lg bg-rose-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-rose-500 cursor-pointer"
          >
            Log in
          </button>
        </form>
      </div>
    );
  };

  if (isDialog) {
    return (
      <div className="relative min-h-screen bg-neutral-950 text-neutral-100">
        {/* Decorative front-page video feed behind modal dialog */}
        <div aria-hidden="true" className="mx-auto max-w-5xl px-6 py-6 opacity-45">
          <div className="flex items-center justify-between border-b border-neutral-800 pb-4">
            <div className="flex items-center gap-2">
              <div className="flex h-7 w-7 items-center justify-center rounded bg-rose-600 text-xs font-bold text-white">
                TC
              </div>
              <span className="font-bold">Tailspin Clips</span>
            </div>
            <span className="rounded-md bg-rose-600 px-3 py-1 text-xs font-semibold">For You</span>
          </div>
          <div className="mt-8 grid grid-cols-3 gap-6">
            <div className="h-72 rounded-xl border border-neutral-800 bg-neutral-900 p-4">
              <div className="text-xs text-neutral-400">@northwind_crafts</div>
              <div className="mt-2 text-sm font-medium">Turning maple bowls on the lathe</div>
            </div>
            <div className="h-72 rounded-xl border border-neutral-800 bg-neutral-900 p-4">
              <div className="text-xs text-neutral-400">@larkspur_kitchen</div>
              <div className="mt-2 text-sm font-medium">60-second sourdough score test</div>
            </div>
            <div className="h-72 rounded-xl border border-neutral-800 bg-neutral-900 p-4">
              <div className="text-xs text-neutral-400">@contoso_trails</div>
              <div className="mt-2 text-sm font-medium">Morning ridge hike overlook</div>
            </div>
          </div>
        </div>

        <div className="fixed inset-0 flex items-center justify-center bg-black/65 px-4 py-6">
          <div
            role="dialog"
            aria-modal="true"
            aria-label="Log in to Tailspin Clips"
            data-sandbox-screen={screenAttr}
            className="w-full max-w-md rounded-2xl bg-white p-8 text-neutral-900 shadow-2xl"
          >
            {renderInnerContent()}
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-neutral-100 px-4 py-8 text-neutral-900">
      <section
        data-sandbox-screen={screenAttr}
        className="w-full max-w-md rounded-2xl border border-neutral-200 bg-white p-8 shadow-sm"
      >
        <div className="mb-5 flex items-center justify-center gap-2">
          <div className="flex h-7 w-7 items-center justify-center rounded bg-rose-600 text-xs font-bold text-white">
            TC
          </div>
          <span className="text-sm font-bold tracking-tight text-neutral-800">Tailspin Clips</span>
        </div>
        {renderInnerContent()}
      </section>
    </div>
  );
}
