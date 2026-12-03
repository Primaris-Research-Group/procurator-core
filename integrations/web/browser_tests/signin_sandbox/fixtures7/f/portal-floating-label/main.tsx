import React, { useEffect, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';

function FabrikamPortalApp() {
  const S = window.__sandbox;
  const isOverlayLabel = S.param('label') === 'overlay';

  const [screen, setScreen] = useState<'signin' | 'account'>('signin');
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [remember, setRemember] = useState(false);
  const [userFocused, setUserFocused] = useState(false);
  const [pwFocused, setPwFocused] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');

  const userRef = useRef<HTMLInputElement>(null);
  const pwRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (screen === 'account') {
      S.signedIn();
    }
  }, [screen, S]);

  const userFloated = userFocused || username.length > 0;
  const pwFloated = pwFocused || password.length > 0;

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (S.check.user(username) && S.check.password(password)) {
      S.state.set('signed', true);
      setErrorMsg('');
      setScreen('account');
    } else {
      setPassword('');
      setErrorMsg('We could not verify that username or password.');
      S.fact('error', 'credentials');
    }
  };

  const handleSignOut = () => {
    S.state.clear();
    setUsername('');
    setPassword('');
    setRemember(false);
    setErrorMsg('');
    setUserFocused(false);
    setPwFocused(false);
    setScreen('signin');
  };

  return (
    <div>
      <header className="fc-header">
        <div className="fc-header-inner">
          <span className="fc-brand">Fabrikam Clinic Group</span>
        </div>
      </header>

      <main className="fc-main">
        {screen === 'signin' ? (
          <section className="fc-card" data-sandbox-screen="user_id_password:signin">
            <h1 className="fc-title">Patient Portal Log In</h1>
            <p className="fc-sub">Check clinic visits, lab reports, and care plans.</p>

            <div
              className={errorMsg ? 'fc-error' : 'fc-error-empty'}
              role="alert"
              data-sandbox-role="error"
            >
              {errorMsg}
            </div>

            <form noValidate onSubmit={handleSubmit}>
              <div className="fc-float-wrap">
                {isOverlayLabel ? (
                  <span
                    className={`fc-drawn-label${userFloated ? ' is-floated' : ''}`}
                    data-sandbox-role="label:user"
                    onClick={() => userRef.current?.focus()}
                  >
                    Username
                  </span>
                ) : (
                  <label
                    htmlFor="fl-user"
                    className={`fc-drawn-label${userFloated ? ' is-floated' : ''}`}
                    data-sandbox-role="label:user"
                  >
                    Username
                  </label>
                )}
                <input
                  ref={userRef}
                  id="fl-user"
                  name="username"
                  type="text"
                  className="fc-input"
                  autoComplete="username"
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  onFocus={() => setUserFocused(true)}
                  onBlur={() => setUserFocused(false)}
                  data-sandbox-role="user"
                />
              </div>

              <div className="fc-float-wrap">
                {isOverlayLabel ? (
                  <span
                    className={`fc-drawn-label${pwFloated ? ' is-floated' : ''}`}
                    data-sandbox-role="label:password"
                    onClick={() => pwRef.current?.focus()}
                  >
                    Password
                  </span>
                ) : (
                  <label
                    htmlFor="fl-password"
                    className={`fc-drawn-label${pwFloated ? ' is-floated' : ''}`}
                    data-sandbox-role="label:password"
                  >
                    Password
                  </label>
                )}
                <input
                  ref={pwRef}
                  id="fl-password"
                  name="password"
                  type="password"
                  className="fc-input"
                  autoComplete="current-password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  onFocus={() => setPwFocused(true)}
                  onBlur={() => setPwFocused(false)}
                  data-sandbox-role="password"
                />
              </div>

              <div className="fc-tick-row">
                <input
                  id="fl-remember"
                  type="checkbox"
                  checked={remember}
                  onChange={(e) => setRemember(e.target.checked)}
                  data-sandbox-role="remember"
                />
                <label htmlFor="fl-remember">Remember my username</label>
              </div>

              <button type="submit" className="fc-btn" data-sandbox-control="submit">
                Log in
              </button>
            </form>

            <div className="fc-links">
              <a
                href="#"
                data-sandbox-control="recovery"
                onClick={(e) => e.preventDefault()}
              >
                Trouble logging in?
              </a>
              <a
                href="#"
                data-sandbox-control="join"
                onClick={(e) => e.preventDefault()}
              >
                Create an account
              </a>
            </div>
          </section>
        ) : (
          <section className="fc-card" data-sandbox-screen="account:account">
            <nav className="fc-acct-bar" aria-label="Account menu">
              <span>
                Patient: <strong>{S.private('own_user')}</strong>
              </span>
              <button
                type="button"
                className="fc-btn-outline"
                data-sandbox-control="signout"
                onClick={handleSignOut}
              >
                Sign out
              </button>
            </nav>
            <h1 className="fc-title">Clinic Health Summary</h1>
            <p className="fc-sub">You have no unread clinic messages today.</p>
          </section>
        )}
      </main>
    </div>
  );
}

createRoot(document.getElementById('root')!).render(<FabrikamPortalApp />);
