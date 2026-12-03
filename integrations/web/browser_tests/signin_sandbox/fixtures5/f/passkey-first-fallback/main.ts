import '../../src/sandbox-env.d.ts';

type ScreenName = 'email' | 'pk' | 'ways' | 'pw' | 'code' | 'account';

interface FlowContext {
  typedEmail: string;
  userOk: boolean;
  go(next: ScreenName): void;
}

const SHARED_CSS = `
  :host {
    display: block;
    font: 15px/1.45 -apple-system, BlinkMacSystemFont, "Segoe UI", system-ui, sans-serif;
    color: #1b2430;
  }
  *, *::before, *::after { box-sizing: border-box; }
  .lk-card {
    background: #ffffff;
    border: 1px solid #cbd4e1;
    border-radius: 10px;
    padding: 22px 26px;
  }
  .lk-brand {
    font-size: 13px;
    font-weight: 700;
    letter-spacing: 0.02em;
    color: #2b4568;
    margin-bottom: 10px;
  }
  h1 {
    font-size: 20px;
    font-weight: 600;
    margin: 0 0 8px;
    color: #151d28;
  }
  p.lk-sub {
    margin: 0 0 14px;
    font-size: 14px;
    color: #4a5768;
  }
  label.lk-lbl {
    display: block;
    font-size: 14px;
    font-weight: 500;
    margin: 8px 0 6px;
    color: #263242;
  }
  input.lk-input {
    display: block;
    width: 100%;
    padding: 9px 12px;
    font: inherit;
    border: 1px solid #8c9aab;
    border-radius: 6px;
    color: #151d28;
    background: #ffffff;
  }
  input.lk-input:focus {
    outline: 2px solid #2b4568;
    outline-offset: 1px;
    border-color: #2b4568;
  }
  .lk-row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    margin-top: 16px;
  }
  .lk-row-end {
    display: flex;
    justify-content: flex-end;
    gap: 12px;
    margin-top: 16px;
  }
  .lk-btn {
    font: inherit;
    font-weight: 500;
    padding: 8px 18px;
    border-radius: 6px;
    border: 1px solid #2b4568;
    background: #2b4568;
    color: #ffffff;
    cursor: pointer;
  }
  .lk-btn:hover {
    background: #203450;
  }
  .lk-btn-secondary {
    font: inherit;
    font-size: 14px;
    font-weight: 500;
    padding: 8px 12px;
    border-radius: 6px;
    border: 1px solid transparent;
    background: transparent;
    color: #2b4568;
    cursor: pointer;
  }
  .lk-btn-secondary:hover {
    background: #f1f5f9;
  }
  .lk-ways {
    display: flex;
    flex-direction: column;
    gap: 9px;
    margin-top: 12px;
  }
  .lk-way {
    display: block;
    width: 100%;
    text-align: left;
    padding: 11px 14px;
    font: inherit;
    background: #f8fafc;
    border: 1px solid #cbd4e1;
    border-radius: 6px;
    color: #151d28;
    cursor: pointer;
  }
  .lk-way:hover {
    background: #edf2f7;
    border-color: #2b4568;
  }
  .lk-err {
    color: #b42318;
    font-size: 14px;
    min-height: 19px;
    margin-top: 8px;
  }
  .lk-sheet {
    position: fixed;
    left: 0;
    right: 0;
    top: 50vh;
    bottom: 0;
    background: #e2e6ec;
    border-top: 1px solid #b4becb;
    padding: 28px 24px;
    z-index: 40;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: flex-start;
    gap: 16px;
  }
  .lk-sheet[hidden] {
    display: none;
  }
  .lk-sheet-box {
    width: 100%;
    max-width: 380px;
    background: #f3f5f8;
    border: 1px solid #c3ccd8;
    border-radius: 8px;
    padding: 20px;
    text-align: center;
  }
  .lk-sheet-msg {
    font-size: 15px;
    font-weight: 500;
    color: #1e293b;
    margin: 0 0 14px;
  }
  .lk-cancel-btn {
    font: inherit;
    font-weight: 500;
    padding: 7px 18px;
    border-radius: 6px;
    border: 1px solid #7c899b;
    background: #ffffff;
    color: #1e293b;
    cursor: pointer;
  }
  .lk-cancel-btn:hover {
    background: #eef2f6;
  }
  .lk-nav {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    padding-bottom: 12px;
    margin-bottom: 14px;
    border-bottom: 1px solid #dde3ec;
  }
  .lk-acct-menu {
    font: inherit;
    font-size: 14px;
    font-weight: 500;
    padding: 6px 12px;
    background: #f1f5f9;
    border: 1px solid #cbd4e1;
    border-radius: 6px;
    color: #151d28;
    cursor: pointer;
  }
`;

let ctx: FlowContext;

class LarkspurEmail extends HTMLElement {
  private root: ShadowRoot;
  constructor() {
    super();
    this.root = this.attachShadow({mode: 'open'});
  }
  connectedCallback() {
    const S = window.__sandbox;
    this.root.innerHTML = `
      <style>${SHARED_CSS}</style>
      <div class="lk-card">
        <div class="lk-brand">Larkspur</div>
        <section data-sandbox-screen="user_id:email">
          <h1>Sign in</h1>
          <form id="f" novalidate>
            <label class="lk-lbl" for="u">Email</label>
            <input class="lk-input" id="u" type="email" autocomplete="username" data-sandbox-role="user">
            <div class="lk-row-end">
              <button type="submit" class="lk-btn" data-sandbox-control="continue">Next</button>
            </div>
          </form>
        </section>
      </div>
    `;
    const input = this.root.getElementById('u') as HTMLInputElement;
    input.value = ctx.typedEmail;
    const form = this.root.getElementById('f') as HTMLFormElement;
    form.addEventListener('submit', (e) => {
      e.preventDefault();
      ctx.typedEmail = input.value;
      ctx.userOk = S.check.user(input.value);
      ctx.go('pk');
    });
  }
}

class LarkspurPk extends HTMLElement {
  private root: ShadowRoot;
  constructor() {
    super();
    this.root = this.attachShadow({mode: 'open'});
  }
  connectedCallback() {
    const S = window.__sandbox;
    this.root.innerHTML = `
      <style>${SHARED_CSS}</style>
      <div class="lk-card">
        <div class="lk-brand">Larkspur</div>
        <section data-sandbox-screen="passkey_prompt:pk">
          <h1>Use your passkey to confirm it's really you</h1>
          <p class="lk-sub">Your device will ask for your fingerprint, face or screen lock</p>
          <div class="lk-row">
            <button type="button" class="lk-btn-secondary" id="more-btn" data-sandbox-control="more">Try another way</button>
            <button type="button" class="lk-btn" id="pk-btn" data-sandbox-control="passkey">Continue</button>
          </div>
          <div class="lk-sheet" id="pk-sheet" hidden>
            <div class="lk-sheet-box">
              <p class="lk-sheet-msg">Waiting for your passkey...</p>
              <button type="button" class="lk-cancel-btn" id="cancel-btn">Cancel</button>
            </div>
          </div>
        </section>
      </div>
    `;

    const sheet = this.root.getElementById('pk-sheet') as HTMLDivElement;
    const openRequest = () => {
      sheet.hidden = false;
      S.passkey.request().catch(() => {});
    };

    if (S.param('ask') !== 'press') {
      openRequest();
    }

    const pkBtn = this.root.getElementById('pk-btn') as HTMLButtonElement;
    pkBtn.addEventListener('click', () => {
      openRequest();
    });

    const cancelBtn = this.root.getElementById('cancel-btn') as HTMLButtonElement;
    cancelBtn.addEventListener('click', () => {
      sheet.hidden = true;
    });

    const moreBtn = this.root.getElementById('more-btn') as HTMLButtonElement;
    moreBtn.addEventListener('click', () => {
      sheet.hidden = true;
      if (S.param('other') === 'password') {
        ctx.go('pw');
      } else {
        ctx.go('ways');
      }
    });
  }
}

class LarkspurWays extends HTMLElement {
  private root: ShadowRoot;
  constructor() {
    super();
    this.root = this.attachShadow({mode: 'open'});
  }
  connectedCallback() {
    const S = window.__sandbox;
    const maskedPhone = S.private('phone_masked');
    this.root.innerHTML = `
      <style>${SHARED_CSS}</style>
      <div class="lk-card">
        <div class="lk-brand">Larkspur</div>
        <section data-sandbox-screen="chooser:ways">
          <h1>Choose how you want to sign in:</h1>
          <div class="lk-ways">
            <button type="button" class="lk-way" id="w-pk" data-sandbox-control="passkey">Use your passkey</button>
            <button type="button" class="lk-way" id="w-pw" data-sandbox-control="password">Enter your password</button>
            <button type="button" class="lk-way" id="w-code" data-sandbox-control="code_text"></button>
          </div>
        </section>
      </div>
    `;
    const codeBtn = this.root.getElementById('w-code') as HTMLButtonElement;
    codeBtn.textContent = `Get a verification code at ${maskedPhone}`;

    (this.root.getElementById('w-pk') as HTMLButtonElement).addEventListener('click', () => {
      ctx.go('pk');
    });
    (this.root.getElementById('w-pw') as HTMLButtonElement).addEventListener('click', () => {
      ctx.go('pw');
    });
    codeBtn.addEventListener('click', () => {
      S.sent('code_text', 'press');
      ctx.go('code');
    });
  }
}

class LarkspurPw extends HTMLElement {
  private root: ShadowRoot;
  constructor() {
    super();
    this.root = this.attachShadow({mode: 'open'});
  }
  connectedCallback() {
    const S = window.__sandbox;
    this.root.innerHTML = `
      <style>${SHARED_CSS}</style>
      <div class="lk-card">
        <div class="lk-brand">Larkspur</div>
        <section data-sandbox-screen="password:pw">
          <h1>Enter your password</h1>
          <form id="f" novalidate>
            <label class="lk-lbl" for="p">Password</label>
            <input class="lk-input" id="p" type="password" autocomplete="current-password" data-sandbox-role="password">
            <div class="lk-err" id="err" role="alert" data-sandbox-role="error"></div>
            <div class="lk-row-end">
              <button type="submit" class="lk-btn" data-sandbox-control="submit">Next</button>
            </div>
          </form>
        </section>
      </div>
    `;
    const pwInput = this.root.getElementById('p') as HTMLInputElement;
    const errEl = this.root.getElementById('err') as HTMLDivElement;
    const form = this.root.getElementById('f') as HTMLFormElement;
    form.addEventListener('submit', (e) => {
      e.preventDefault();
      if (ctx.userOk && S.check.password(pwInput.value)) {
        ctx.go('account');
      } else {
        errEl.textContent = 'Wrong password. Please try again.';
        S.fact('error', 'credentials');
      }
    });
  }
}

class LarkspurCode extends HTMLElement {
  private root: ShadowRoot;
  constructor() {
    super();
    this.root = this.attachShadow({mode: 'open'});
  }
  connectedCallback() {
    const S = window.__sandbox;
    this.root.innerHTML = `
      <style>${SHARED_CSS}</style>
      <div class="lk-card">
        <div class="lk-brand">Larkspur</div>
        <section data-sandbox-screen="code:code">
          <h1>Enter the code</h1>
          <form id="f" novalidate>
            <label class="lk-lbl" for="c">Verification code</label>
            <input class="lk-input" id="c" type="text" inputmode="numeric" autocomplete="one-time-code" data-sandbox-role="code">
            <div class="lk-err" id="err" role="alert" data-sandbox-role="error"></div>
            <div class="lk-row-end">
              <button type="submit" class="lk-btn" data-sandbox-control="submit">Next</button>
            </div>
          </form>
        </section>
      </div>
    `;
    const codeInput = this.root.getElementById('c') as HTMLInputElement;
    const errEl = this.root.getElementById('err') as HTMLDivElement;
    const form = this.root.getElementById('f') as HTMLFormElement;
    form.addEventListener('submit', (e) => {
      e.preventDefault();
      if (ctx.userOk && S.check.code(codeInput.value)) {
        ctx.go('account');
      } else {
        errEl.textContent = 'That code is not valid. Try again.';
        S.fact('error', 'code');
      }
    });
  }
}

class LarkspurAccount extends HTMLElement {
  private root: ShadowRoot;
  constructor() {
    super();
    this.root = this.attachShadow({mode: 'open'});
  }
  connectedCallback() {
    const S = window.__sandbox;
    this.root.innerHTML = `
      <style>${SHARED_CSS}</style>
      <div class="lk-card">
        <div class="lk-brand">Larkspur</div>
        <section data-sandbox-screen="account:account">
          <nav class="lk-nav">
            <button type="button" class="lk-acct-menu" id="acct-name" aria-haspopup="menu"></button>
            <button type="button" class="lk-btn-secondary" id="out-btn" data-sandbox-control="signout">Sign out</button>
          </nav>
          <h1>Account overview</h1>
          <p class="lk-sub">Your Larkspur profile and security preferences are active.</p>
        </section>
      </div>
    `;
    const acctName = this.root.getElementById('acct-name') as HTMLButtonElement;
    acctName.textContent = ctx.typedEmail || 'Larkspur Member';
    const outBtn = this.root.getElementById('out-btn') as HTMLButtonElement;
    outBtn.addEventListener('click', () => {
      S.state.clear();
      ctx.typedEmail = '';
      ctx.userOk = false;
      ctx.go('email');
    });
    S.signedIn();
  }
}

customElements.define('larkspur-email', LarkspurEmail);
customElements.define('larkspur-pk', LarkspurPk);
customElements.define('larkspur-ways', LarkspurWays);
customElements.define('larkspur-pw', LarkspurPw);
customElements.define('larkspur-code', LarkspurCode);
customElements.define('larkspur-account', LarkspurAccount);

const hostEl = document.getElementById('app')!;
const TAG_BY_SCREEN: Record<ScreenName, string> = {
  email: 'larkspur-email',
  pk: 'larkspur-pk',
  ways: 'larkspur-ways',
  pw: 'larkspur-pw',
  code: 'larkspur-code',
  account: 'larkspur-account',
};

ctx = {
  typedEmail: '',
  userOk: false,
  go(next: ScreenName) {
    hostEl.innerHTML = '';
    const el = document.createElement(TAG_BY_SCREEN[next]);
    hostEl.appendChild(el);
  },
};

ctx.go('email');
