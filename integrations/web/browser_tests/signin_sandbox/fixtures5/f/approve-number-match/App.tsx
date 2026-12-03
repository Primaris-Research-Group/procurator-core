import React, {useEffect, useRef, useState} from 'react';

type ScreenId = 'email' | 'pw' | 'match' | 'other' | 'code' | 'stay' | 'denied' | 'account';

export default function App() {
  const S = window.__sandbox;
  const [screen, setScreen] = useState<ScreenId>('email');
  const [email, setEmail] = useState('');
  const [userOk, setUserOk] = useState(false);
  const [password, setPassword] = useState('');
  const [pwError, setPwError] = useState('');
  const [matchNumber, setMatchNumber] = useState('');
  const [trust90, setTrust90] = useState(false);
  const [codeValue, setCodeValue] = useState('');
  const [codeError, setCodeError] = useState('');
  const [dontShowStay, setDontShowStay] = useState(false);
  const [accountMenuOpen, setAccountMenuOpen] = useState(false);

  const pushSentFirstRef = useRef(false);
  const approvalRunIdRef = useRef(0);
  const trust90Ref = useRef(trust90);
  trust90Ref.current = trust90;

  const openMatchFirstTimeOrLater = () => {
    if (!pushSentFirstRef.current) {
      pushSentFirstRef.current = true;
      S.sent('push', 'page');
      const num = S.approval.start(2);
      setMatchNumber(num);
    }
    approvalRunIdRef.current += 1;
    setScreen('match');
  };

  useEffect(() => {
    if (screen !== 'match') return;
    let settled = false;
    const finish = (outcome: 'approved' | 'denied' | 'timeout') => {
      if (settled) return;
      settled = true;
      if (outcome === 'approved') {
        S.fact('trust', trust90Ref.current ? 'yes' : 'no');
        setScreen('stay');
      } else if (outcome === 'denied') {
        S.fact('trust', trust90Ref.current ? 'yes' : 'no');
        setScreen('denied');
      } else {
        setScreen('denied');
      }
    };

    const timerId = S.clock.after(60000, () => finish('timeout'));
    S.approval.result().then((res) => finish(res));

    return () => {
      settled = true;
      S.clock.cancel(timerId);
    };
  }, [screen, approvalRunIdRef.current, S]);

  useEffect(() => {
    if (screen === 'account') {
      S.signedIn();
    }
  }, [screen, S]);

  const handleEmailSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const ok = S.check.user(email);
    setUserOk(ok);
    setPassword('');
    setPwError('');
    setScreen('pw');
  };

  const handlePwSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (userOk && S.check.password(password)) {
      setPwError('');
      openMatchFirstTimeOrLater();
    } else {
      setPwError('Your account or password is incorrect.');
      S.fact('error', 'credentials');
    }
  };

  const handleChooseTextCode = () => {
    S.sent('code_text', 'press');
    setCodeValue('');
    setCodeError('');
    setScreen('code');
  };

  const handleChooseAppCode = () => {
    setCodeValue('');
    setCodeError('');
    setScreen('code');
  };

  const handleCodeSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (S.check.code(codeValue)) {
      setCodeError('');
      setScreen('stay');
    } else {
      setCodeError('That verification code did not match. Please try again.');
      S.fact('error', 'code');
    }
  };

  const handleSendAnotherPush = () => {
    S.sent('push', 'press');
    const num = S.approval.start(2);
    setMatchNumber(num);
    approvalRunIdRef.current += 1;
    setScreen('match');
  };

  const handleStayChoice = (choice: 'yes' | 'no') => {
    S.fact('stay', choice);
    setScreen('account');
  };

  const handleSignOut = () => {
    S.state.clear();
    pushSentFirstRef.current = false;
    setEmail('');
    setUserOk(false);
    setPassword('');
    setPwError('');
    setMatchNumber('');
    setTrust90(false);
    setCodeValue('');
    setCodeError('');
    setDontShowStay(false);
    setAccountMenuOpen(false);
    setScreen('email');
  };

  const maskedPhone = screen === 'other' ? S.private('phone_masked') : '';

  return (
    <div className="nw-shell">
      <div className="nw-brand">Northwind Workspace</div>

      {screen === 'email' && (
        <section data-sandbox-screen="user_id:email">
          <h1 className="nw-title">Sign in</h1>
          <form onSubmit={handleEmailSubmit} noValidate>
            <label className="nw-label" htmlFor="nw-user-box">
              Email or phone
            </label>
            <input
              id="nw-user-box"
              className="nw-input"
              type="text"
              autoComplete="username"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              data-sandbox-role="user"
            />
            <div>
              <a
                href="#recovery"
                className="nw-link"
                data-sandbox-control="recovery"
                onClick={(e) => e.preventDefault()}
              >
                Can&apos;t access your account?
              </a>
            </div>
            <div className="nw-actions">
              <button type="submit" className="nw-btn" data-sandbox-control="continue">
                Next
              </button>
            </div>
          </form>
        </section>
      )}

      {screen === 'pw' && (
        <section data-sandbox-screen="password:pw">
          <div>
            <button
              type="button"
              className="nw-back-pill"
              data-sandbox-control="not_you"
              onClick={() => {
                setPassword('');
                setPwError('');
                setScreen('email');
              }}
            >
              <span aria-hidden="true">&larr;</span>
              <span>{email || 'Account'}</span>
            </button>
          </div>
          <h1 className="nw-title">Enter password</h1>
          <form onSubmit={handlePwSubmit} noValidate>
            <label className="nw-label" htmlFor="nw-pw-box">
              Password
            </label>
            <input
              id="nw-pw-box"
              className="nw-input"
              type="password"
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              data-sandbox-role="password"
            />
            <div className="nw-err" role="alert" data-sandbox-role="error">
              {pwError}
            </div>
            <div>
              <a
                href="#forgot"
                className="nw-link"
                data-sandbox-control="recovery"
                onClick={(e) => e.preventDefault()}
              >
                Forgot my password
              </a>
            </div>
            <div className="nw-actions">
              <button type="submit" className="nw-btn" data-sandbox-control="submit">
                Sign in
              </button>
            </div>
          </form>
        </section>
      )}

      {screen === 'match' && (
        <section data-sandbox-screen="approve_elsewhere:match">
          <h1 className="nw-title">Approve sign in request</h1>
          <p className="nw-sub">
            Open your authenticator app, and enter the number shown to sign in.
          </p>
          <div className="nw-number-box" data-sandbox-role="number">
            {matchNumber}
          </div>
          <div className="nw-check-row">
            <input
              id="nw-trust-box"
              type="checkbox"
              checked={trust90}
              onChange={(e) => setTrust90(e.target.checked)}
              data-sandbox-role="trust"
            />
            <label htmlFor="nw-trust-box">Don&apos;t ask again for 90 days</label>
          </div>
          <div>
            <button
              type="button"
              className="nw-link"
              data-sandbox-control="more"
              onClick={() => setScreen('other')}
            >
              I can&apos;t use my authenticator app right now
            </button>
          </div>
        </section>
      )}

      {screen === 'other' && (
        <section data-sandbox-screen="chooser:other">
          <h1 className="nw-title">Verify your identity</h1>
          <div className="nw-way-list">
            <button
              type="button"
              className="nw-way-btn"
              data-sandbox-control="code_text"
              onClick={handleChooseTextCode}
            >
              Text {maskedPhone}
            </button>
            <button
              type="button"
              className="nw-way-btn"
              data-sandbox-control="code_app"
              onClick={handleChooseAppCode}
            >
              Use a verification code from the app
            </button>
          </div>
        </section>
      )}

      {screen === 'code' && (
        <section data-sandbox-screen="code:code">
          <h1 className="nw-title">Enter code</h1>
          <form onSubmit={handleCodeSubmit} noValidate>
            <label className="nw-label" htmlFor="nw-code-box">
              Verification code
            </label>
            <input
              id="nw-code-box"
              className="nw-input"
              type="text"
              inputMode="numeric"
              autoComplete="one-time-code"
              value={codeValue}
              onChange={(e) => setCodeValue(e.target.value)}
              data-sandbox-role="code"
            />
            <div className="nw-err" role="alert" data-sandbox-role="error">
              {codeError}
            </div>
            <div className="nw-actions">
              <button type="submit" className="nw-btn" data-sandbox-control="submit">
                Verify
              </button>
            </div>
          </form>
        </section>
      )}

      {screen === 'stay' && (
        <section data-sandbox-screen="interstitial:stay">
          <h1 className="nw-title">Stay signed in?</h1>
          <p className="nw-sub">
            Do this to reduce the number of times you are asked to sign in.
          </p>
          <div className="nw-check-row">
            <input
              id="nw-stay-hide"
              type="checkbox"
              checked={dontShowStay}
              onChange={(e) => setDontShowStay(e.target.checked)}
            />
            <label htmlFor="nw-stay-hide">Don&apos;t show this again</label>
          </div>
          <div className="nw-actions">
            <button
              type="button"
              className="nw-btn nw-btn-secondary"
              data-sandbox-control="stay_no"
              onClick={() => handleStayChoice('no')}
            >
              No
            </button>
            <button
              type="button"
              className="nw-btn"
              data-sandbox-control="stay_yes"
              onClick={() => handleStayChoice('yes')}
            >
              Yes
            </button>
          </div>
        </section>
      )}

      {screen === 'denied' && (
        <section data-sandbox-screen="expired:denied">
          <h1 className="nw-title">We didn&apos;t hear from you</h1>
          <p className="nw-sub">
            Your sign-in request was not approved in time or was declined.
          </p>
          <div className="nw-way-list">
            <button
              type="button"
              className="nw-way-btn"
              data-sandbox-control="push"
              onClick={handleSendAnotherPush}
            >
              Send another request
            </button>
            <button
              type="button"
              className="nw-way-btn"
              data-sandbox-control="more"
              onClick={() => setScreen('other')}
            >
              Sign in another way
            </button>
          </div>
        </section>
      )}

      {screen === 'account' && (
        <section data-sandbox-screen="account:account">
          <div className="nw-account-bar">
            <button
              type="button"
              className="nw-menu-btn"
              aria-haspopup="menu"
              aria-expanded={accountMenuOpen}
              onClick={() => setAccountMenuOpen((o) => !o)}
            >
              {email || 'Workspace Member'}
            </button>
            <button
              type="button"
              className="nw-btn nw-btn-secondary"
              data-sandbox-control="signout"
              onClick={handleSignOut}
            >
              Sign out
            </button>
          </div>
          <h1 className="nw-title">Welcome back</h1>
          <p className="nw-sub">
            Your Northwind Workspace documents and team folders are ready.
          </p>
        </section>
      )}
    </div>
  );
}
