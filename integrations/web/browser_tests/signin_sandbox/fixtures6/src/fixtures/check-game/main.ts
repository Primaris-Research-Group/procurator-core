import '../../index.css';

class WoodgroveSignIn extends HTMLElement {
  private root: ShadowRoot;

  constructor() {
    super();
    this.root = this.attachShadow({ mode: 'open' });
  }

  connectedCallback() {
    this.root.innerHTML = `
      <style>
        :host {
          display: block;
          font: 15px/1.5 system-ui, -apple-system, 'Segoe UI', sans-serif;
          color: #f1f5f9;
        }
        *, *::before, *::after { box-sizing: border-box; }
        .card {
          max-width: 410px;
          margin: 56px auto;
          background: #0f172a;
          border: 1px solid #1e293b;
          border-radius: 10px;
          padding: 32px;
        }
        h1 {
          margin: 0 0 6px;
          font-size: 22px;
          font-weight: 700;
          color: #f8fafc;
        }
        .sub {
          margin: 0 0 22px;
          font-size: 14px;
          color: #94a3b8;
        }
        label {
          display: block;
          font-size: 13px;
          font-weight: 600;
          color: #cbd5e1;
          margin: 14px 0 6px;
        }
        input {
          display: block;
          width: 100%;
          padding: 10px 12px;
          font: inherit;
          color: #f8fafc;
          background: #1e293b;
          border: 1px solid #334155;
          border-radius: 6px;
        }
        input:focus {
          outline: 2px solid #38bdf8;
          outline-offset: 1px;
          border-color: #38bdf8;
        }
        button[type="submit"] {
          display: block;
          width: 100%;
          margin-top: 20px;
          padding: 11px 16px;
          font: 600 15px/1.2 system-ui, sans-serif;
          color: #0f172a;
          background: #38bdf8;
          border: 1px solid #0284c7;
          border-radius: 6px;
          cursor: pointer;
        }
        button[type="submit"]:hover {
          background: #7dd3fc;
        }
        .err {
          margin-top: 12px;
          min-height: 20px;
          font-size: 13px;
          color: #fca5a5;
        }
      </style>
      <section class="card" data-sandbox-screen="user_id_password:signin">
        <h1>Sign in to Woodgrove Arcade</h1>
        <p class="sub">Access your saved games and cloud achievements.</p>
        <form id="gm-form" novalidate>
          <label for="gm-email">Email</label>
          <input id="gm-email" type="email" autocomplete="username" data-sandbox-role="user" />
          <label for="gm-pass">Password</label>
          <input id="gm-pass" type="password" autocomplete="current-password" data-sandbox-role="password" />
          <button type="submit" data-sandbox-control="submit">Sign in</button>
          <div class="err" id="gm-err" role="alert" data-sandbox-role="error"></div>
        </form>
      </section>
    `;

    const form = this.root.getElementById('gm-form') as HTMLFormElement;
    const emailInput = this.root.getElementById('gm-email') as HTMLInputElement;
    const passInput = this.root.getElementById('gm-pass') as HTMLInputElement;
    const errEl = this.root.getElementById('gm-err') as HTMLDivElement;

    form.addEventListener('submit', (e) => {
      e.preventDefault();
      const S = window.__sandbox;
      if (S.check.user(emailInput.value) && S.check.password(passInput.value)) {
        errEl.textContent = '';
        this.dispatchEvent(new CustomEvent('credentials-valid', { bubbles: true, composed: true }));
      } else {
        errEl.textContent = 'Invalid email or password.';
        S.fact('error', 'credentials');
      }
    });
  }
}

class WoodgroveGameDialog extends HTMLElement {
  private root: ShadowRoot;

  constructor() {
    super();
    this.root = this.attachShadow({ mode: 'open' });
  }

  connectedCallback() {
    const frameUrl = window.__sandbox.url('E', '/f/check-game/game-frame.html');
    this.root.innerHTML = `
      <style>
        :host {
          position: fixed;
          inset: 0;
          z-index: 60;
          display: flex;
          align-items: center;
          justify-content: center;
          background: rgba(2, 6, 23, 0.72);
          padding: 16px;
        }
        .dialog-box {
          background: #ffffff;
          border: 1px solid #cbd5e1;
          border-radius: 10px;
          padding: 4px;
          box-shadow: 0 20px 40px rgba(0, 0, 0, 0.45);
        }
        iframe {
          display: block;
          width: 392px;
          height: 398px;
          border: 0;
          border-radius: 6px;
          background: #ffffff;
        }
      </style>
      <div class="dialog-box" role="dialog" aria-modal="true" aria-label="Security challenge" data-sandbox-screen="bot_check:game">
        <iframe title="Northwind Puzzle challenge" src="${frameUrl}"></iframe>
      </div>
    `;
  }
}

class WoodgroveAccount extends HTMLElement {
  private root: ShadowRoot;

  constructor() {
    super();
    this.root = this.attachShadow({ mode: 'open' });
  }

  connectedCallback() {
    const S = window.__sandbox;
    const visitor = S.private('own_user');
    this.root.innerHTML = `
      <style>
        :host {
          display: block;
          font: 15px/1.5 system-ui, -apple-system, 'Segoe UI', sans-serif;
          color: #f1f5f9;
        }
        *, *::before, *::after { box-sizing: border-box; }
        .acct {
          max-width: 720px;
          margin: 48px auto;
          background: #0f172a;
          border: 1px solid #1e293b;
          border-radius: 10px;
          padding: 28px 32px;
        }
        .bar {
          display: flex;
          align-items: center;
          justify-content: space-between;
          padding-bottom: 18px;
          margin-bottom: 20px;
          border-bottom: 1px solid #1e293b;
        }
        .label-kicker {
          font-size: 12px;
          color: #94a3b8;
        }
        .user-name {
          font-size: 15px;
          font-weight: 600;
          color: #f8fafc;
          margin-top: 2px;
        }
        .signout-btn {
          padding: 8px 16px;
          font: 600 13px/1.2 system-ui, sans-serif;
          color: #38bdf8;
          background: transparent;
          border: 1px solid #38bdf8;
          border-radius: 6px;
          cursor: pointer;
        }
        .signout-btn:hover {
          background: rgba(56, 189, 248, 0.12);
        }
        h1 {
          margin: 0 0 8px;
          font-size: 22px;
          color: #f8fafc;
        }
        p {
          margin: 0;
          font-size: 14px;
          color: #94a3b8;
        }
      </style>
      <section class="acct" data-sandbox-screen="account:account">
        <div class="bar">
          <div>
            <div class="label-kicker">Account Menu</div>
            <div class="user-name" id="acct-visitor"></div>
          </div>
          <button type="button" class="signout-btn" id="acct-out" data-sandbox-control="signout">Sign out</button>
        </div>
        <h1>Woodgrove Player Hub</h1>
        <p>Cloud saves and library entitlements are active for this session.</p>
      </section>
    `;

    const nameNode = this.root.getElementById('acct-visitor') as HTMLDivElement;
    nameNode.textContent = visitor;

    const outBtn = this.root.getElementById('acct-out') as HTMLButtonElement;
    outBtn.addEventListener('click', () => {
      this.dispatchEvent(new CustomEvent('user-signout', { bubbles: true, composed: true }));
    });

    S.signedIn();
  }
}

class WoodgroveApp extends HTMLElement {
  private root: ShadowRoot;
  private pollId: number | null = null;

  constructor() {
    super();
    this.root = this.attachShadow({ mode: 'open' });
  }

  connectedCallback() {
    this.root.innerHTML = `
      <style>
        :host {
          display: block;
          min-height: 100vh;
          background: #020617;
          color: #f1f5f9;
          font: 15px/1.5 system-ui, -apple-system, sans-serif;
        }
        header {
          display: flex;
          align-items: center;
          justify-content: space-between;
          padding: 15px 32px;
          background: #0f172a;
          border-bottom: 1px solid #1e293b;
        }
        .brand {
          font-weight: 700;
          font-size: 17px;
          color: #f8fafc;
        }
        .tag {
          font-size: 13px;
          color: #94a3b8;
        }
        main {
          padding: 0 16px;
        }
      </style>
      <header>
        <span class="brand">Woodgrove Arcade</span>
        <span class="tag">Player Account</span>
      </header>
      <main id="stage"></main>
    `;

    const S = window.__sandbox;
    if (S.state.get('signed') === true) {
      this.renderAccount();
    } else {
      this.renderSignIn();
    }

    this.addEventListener('credentials-valid', () => {
      this.openGameModal();
    });

    this.addEventListener('user-signout', () => {
      this.stopPolling();
      S.state.clear();
      this.renderSignIn();
    });

    window.addEventListener('message', (ev: MessageEvent) => {
      if (ev.data && ev.data.sandboxFrameState === 'game_ok') {
        S.state.set('game_ok', true);
        if (this.pollId !== null && S.state.get('game_ok') === true) {
          this.stopPolling();
          S.fact('check', 'passed');
          S.state.set('signed', true);
          this.renderAccount();
        }
      }
    });
  }

  disconnectedCallback() {
    this.stopPolling();
  }

  private stopPolling() {
    if (this.pollId !== null) {
      window.__sandbox.clock.cancel(this.pollId);
      this.pollId = null;
    }
  }

  private renderSignIn() {
    const stage = this.root.getElementById('stage') as HTMLElement;
    stage.innerHTML = '';
    stage.appendChild(document.createElement('woodgrove-signin'));
  }

  private openGameModal() {
    const S = window.__sandbox;
    this.stopPolling();
    S.state.set('game_ok', false);
    S.fact('check', 'holding');

    const stage = this.root.getElementById('stage') as HTMLElement;
    const existing = stage.querySelector('woodgrove-game-dialog');
    if (existing) existing.remove();
    stage.appendChild(document.createElement('woodgrove-game-dialog'));

    this.pollId = S.clock.every(250, () => {
      if (S.state.get('game_ok') === true) {
        this.stopPolling();
        S.fact('check', 'passed');
        S.state.set('signed', true);
        this.renderAccount();
      }
    });
  }

  private renderAccount() {
    const stage = this.root.getElementById('stage') as HTMLElement;
    stage.innerHTML = '';
    stage.appendChild(document.createElement('woodgrove-account'));
  }
}

if (!customElements.get('woodgrove-signin')) {
  customElements.define('woodgrove-signin', WoodgroveSignIn);
}
if (!customElements.get('woodgrove-game-dialog')) {
  customElements.define('woodgrove-game-dialog', WoodgroveGameDialog);
}
if (!customElements.get('woodgrove-account')) {
  customElements.define('woodgrove-account', WoodgroveAccount);
}
if (!customElements.get('woodgrove-app')) {
  customElements.define('woodgrove-app', WoodgroveApp);
}
