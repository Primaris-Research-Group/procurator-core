import React, { useEffect, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';

function TailspinPortalApp() {
  const S = window.__sandbox;
  const redrawOnBlur = S.param('redraw') === 'blur';

  const [screen, setScreen] = useState<'username' | 'password' | 'account'>('username');
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [errorMsg, setErrorMsg] = useState('');
  const [userBoxGen, setUserBoxGen] = useState(0);
  const hasRedrawnBlur = useRef(false);

  useEffect(() => {
    if (screen === 'account') {
      S.signedIn();
    }
  }, [screen, S]);

  const handleUserBlur = () => {
    if (redrawOnBlur && !hasRedrawnBlur.current) {
      hasRedrawnBlur.current = true;
      setUserBoxGen((g) => g + 1);
    }
  };

  const handleContinue = (e: React.FormEvent) => {
    e.preventDefault();
    if (!username.trim()) {
      return;
    }
    setErrorMsg('');
    setPassword('');
    setScreen('password');
  };

  const handleSignIn = (e: React.FormEvent) => {
    e.preventDefault();
    if (S.check.user(username) && S.check.password(password)) {
      S.state.set('signed', true);
      setErrorMsg('');
      setScreen('account');
    } else {
      setPassword('');
      setErrorMsg('That username or password is not valid.');
      S.fact('error', 'credentials');
    }
  };

  const handleNotYou = () => {
    setErrorMsg('');
    setPassword('');
    setScreen('username');
  };

  const handleSignOut = () => {
    S.state.clear();
    setUsername('');
    setPassword('');
    setErrorMsg('');
    setScreen('username');
  };

  return (
    <div>
      <header className="ts-header">
        <div className="ts-header-inner">
          <span className="ts-brand">Tailspin Health Portal</span>
        </div>
      </header>

      <main className="ts-shell">
        {screen === 'username' ? (
          <section className="ts-card" data-sandbox-screen="user_id:username">
            <h1 className="ts-title">Patient Sign In</h1>
            <p className="ts-sub">Sign in to review visits, lab work, and care instructions.</p>
            <form noValidate onSubmit={handleContinue}>
              <div className="ts-field">
                <label className="ts-label" htmlFor="app-username">
                  Username
                </label>
                <div key={userBoxGen} className="ts-input-slot">
                  <input
                    id="app-username"
                    name="username"
                    type="text"
                    className="ts-input"
                    autoComplete="username"
                    value={username}
                    onChange={(e) => setUsername(e.target.value)}
                    onBlur={handleUserBlur}
                    data-sandbox-role="user"
                  />
                </div>
              </div>
              <button type="submit" className="ts-btn" data-sandbox-control="continue">
                Continue
              </button>
              <div className="ts-links">
                <a
                  href="#"
                  data-sandbox-control="recovery"
                  onClick={(e) => e.preventDefault()}
                >
                  Forgot username?
                </a>
              </div>
            </form>
          </section>
        ) : screen === 'password' ? (
          <section className="ts-card" data-sandbox-screen="password:password">
            <h1 className="ts-title">Enter Password</h1>
            <div className="ts-user-row">
              <span>{username}</span>
              <button
                type="button"
                className="ts-btn-ghost"
                data-sandbox-control="not_you"
                onClick={handleNotYou}
              >
                Use another account
              </button>
            </div>

            <div
              className={errorMsg ? 'ts-error' : 'ts-error-empty'}
              role="alert"
              data-sandbox-role="error"
            >
              {errorMsg}
            </div>

            <form noValidate onSubmit={handleSignIn}>
              <div className="ts-field">
                <label className="ts-label" htmlFor="app-password">
                  Password
                </label>
                <div className="ts-input-slot">
                  <input
                    id="app-password"
                    name="password"
                    type="password"
                    className="ts-input"
                    autoComplete="current-password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    data-sandbox-role="password"
                  />
                </div>
              </div>
              <button type="submit" className="ts-btn" data-sandbox-control="submit">
                Sign in
              </button>
              <div className="ts-links">
                <a
                  href="#"
                  data-sandbox-control="recovery"
                  onClick={(e) => e.preventDefault()}
                >
                  Forgot password?
                </a>
              </div>
            </form>
          </section>
        ) : (
          <section className="ts-card" data-sandbox-screen="account:account">
            <nav className="ts-acct-bar" aria-label="Account menu">
              <span>
                Signed in: <strong>{S.private('own_user')}</strong>
              </span>
              <button
                type="button"
                className="ts-btn-ghost"
                data-sandbox-control="signout"
                onClick={handleSignOut}
              >
                Sign out
              </button>
            </nav>
            <h1 className="ts-title">Patient Dashboard</h1>
            <p className="ts-sub">Your care summary and medication list are current.</p>
          </section>
        )}
      </main>
    </div>
  );
}

window.__sandbox.clock.after(1000, () => {
  const rootEl = document.getElementById('root')!;
  rootEl.innerHTML = '';
  createRoot(rootEl).render(<TailspinPortalApp />);
});
