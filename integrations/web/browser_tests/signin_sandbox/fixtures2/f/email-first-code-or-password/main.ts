import tailwindCss from '../../src/index.css?inline';
import '../../src/sandbox-types';

type ScreenId = 'email' | 'pw' | 'code' | 'account';

const S = window.__sandbox;
const sharedSheet = new CSSStyleSheet();
sharedSheet.replaceSync(tailwindCss);

let navigateTo: (next: ScreenId) => void = () => {};

function applyStyles(sr: ShadowRoot) {
  sr.adoptedStyleSheets = [sharedSheet];
}

class WgEmailScreen extends HTMLElement {
  constructor() {
    super();
    const sr = this.attachShadow({ mode: 'open' });
    applyStyles(sr);
    sr.innerHTML = `
      <div class="flex min-h-screen flex-col items-center justify-center bg-stone-100 px-4 py-12">
        <div class="w-full max-w-md rounded-lg border border-stone-200 bg-white p-8">
          <div class="mb-5 text-base font-bold tracking-tight text-emerald-900">Woodgrove</div>
          <section data-sandbox-screen="user_id:email">
            <h1 class="text-xl font-semibold text-stone-900">Log in to Woodgrove</h1>
            <form id="f-email" novalidate class="mt-5">
              <label for="wg-email" data-sandbox-role="label:user" class="block text-sm font-medium text-stone-800">
                Email address
              </label>
              <input
                id="wg-email"
                type="email"
                autocomplete="username"
                data-sandbox-role="user"
                class="mt-1.5 block w-full rounded-md border border-stone-300 bg-white px-3.5 py-2.5 text-sm text-stone-900 focus:border-emerald-800 focus:outline-none"
              />
              <button
                type="submit"
                id="wg-continue"
                data-sandbox-control="continue"
                class="mt-4 w-full rounded-md bg-emerald-800 px-4 py-2.5 text-sm font-semibold text-white hover:bg-emerald-900 cursor-pointer"
              >
                Continue
              </button>
            </form>
            <div class="my-5 flex items-center gap-3">
              <div class="h-px flex-1 bg-stone-200"></div>
              <span class="text-xs font-medium text-stone-500">or</span>
              <div class="h-px flex-1 bg-stone-200"></div>
            </div>
            <div class="flex flex-col gap-2.5">
              <button
                type="button"
                id="wg-social-google"
                data-sandbox-control="social"
                class="w-full rounded-md border border-stone-300 bg-white px-4 py-2.5 text-sm font-medium text-stone-800 hover:bg-stone-50 cursor-pointer"
              >
                Continue with Google
              </button>
              <button
                type="button"
                id="wg-social-apple"
                data-sandbox-control="social"
                class="w-full rounded-md border border-stone-300 bg-white px-4 py-2.5 text-sm font-medium text-stone-800 hover:bg-stone-50 cursor-pointer"
              >
                Continue with Apple
              </button>
            </div>
          </section>
        </div>
      </div>
    `;

    const form = sr.getElementById('f-email') as HTMLFormElement;
    const input = sr.getElementById('wg-email') as HTMLInputElement;
    form.addEventListener('submit', (e) => {
      e.preventDefault();
      S.state.set('user_ok', S.check.user(input.value));
      S.state.set('auto_code_sent', false);
      if (S.param('first') === 'code') {
        navigateTo('code');
      } else {
        navigateTo('pw');
      }
    });
  }
}

class WgPasswordScreen extends HTMLElement {
  constructor() {
    super();
    const sr = this.attachShadow({ mode: 'open' });
    applyStyles(sr);
    sr.innerHTML = `
      <div class="flex min-h-screen flex-col items-center justify-center bg-stone-100 px-4 py-12">
        <div class="w-full max-w-md rounded-lg border border-stone-200 bg-white p-8">
          <div class="mb-5 text-base font-bold tracking-tight text-emerald-900">Woodgrove</div>
          <section data-sandbox-screen="password:pw">
            <h1 class="text-xl font-semibold text-stone-900">Enter your password</h1>
            <form id="f-pw" novalidate class="mt-5">
              <label for="wg-pw" data-sandbox-role="label:password" class="block text-sm font-medium text-stone-800">
                Password
              </label>
              <input
                id="wg-pw"
                type="password"
                autocomplete="current-password"
                data-sandbox-role="password"
                class="mt-1.5 block w-full rounded-md border border-stone-300 bg-white px-3.5 py-2.5 text-sm text-stone-900 focus:border-emerald-800 focus:outline-none"
              />
              <div id="wg-pw-err" role="alert" data-sandbox-role="error" class="mt-2 min-h-5 text-sm text-red-700"></div>
              <button
                type="submit"
                id="wg-login-pw"
                data-sandbox-control="submit"
                class="mt-3 w-full rounded-md bg-emerald-800 px-4 py-2.5 text-sm font-semibold text-white hover:bg-emerald-900 cursor-pointer"
              >
                Log in
              </button>
              <div class="mt-4 text-center">
                <button
                  type="button"
                  id="wg-use-code"
                  data-sandbox-control="code_email"
                  class="text-sm font-medium text-emerald-900 hover:underline cursor-pointer"
                >
                  Log in with a code instead
                </button>
              </div>
            </form>
          </section>
        </div>
      </div>
    `;

    const form = sr.getElementById('f-pw') as HTMLFormElement;
    const input = sr.getElementById('wg-pw') as HTMLInputElement;
    const errEl = sr.getElementById('wg-pw-err') as HTMLElement;
    const codeBtn = sr.getElementById('wg-use-code') as HTMLButtonElement;

    form.addEventListener('submit', (e) => {
      e.preventDefault();
      if (S.state.get('user_ok') === true && S.check.password(input.value)) {
        S.state.set('signed', true);
        navigateTo('account');
      } else {
        errEl.textContent = 'Incorrect email or password.';
        S.fact('error', 'credentials');
      }
    });

    codeBtn.addEventListener('click', () => {
      S.sent('code_email', 'press');
      navigateTo('code');
    });
  }
}

class WgCodeScreen extends HTMLElement {
  constructor() {
    super();
    const sr = this.attachShadow({ mode: 'open' });
    applyStyles(sr);
    sr.innerHTML = `
      <div class="flex min-h-screen flex-col items-center justify-center bg-stone-100 px-4 py-12">
        <div class="w-full max-w-md rounded-lg border border-stone-200 bg-white p-8">
          <div class="mb-5 text-base font-bold tracking-tight text-emerald-900">Woodgrove</div>
          <section data-sandbox-screen="code:code">
            <h1 class="text-xl font-semibold text-stone-900">
              Enter the 6-digit code we sent to your email
            </h1>
            <form id="f-code" novalidate class="mt-5">
              <label for="wg-code" class="block text-sm font-medium text-stone-800">
                6-digit verification code
              </label>
              <input
                id="wg-code"
                type="text"
                inputmode="numeric"
                autocomplete="one-time-code"
                data-sandbox-role="code"
                class="mt-1.5 block w-full rounded-md border border-stone-300 bg-white px-3.5 py-2.5 text-sm tabular-nums text-stone-900 focus:border-emerald-800 focus:outline-none"
              />
              <div id="wg-code-err" role="alert" data-sandbox-role="error" class="mt-2 min-h-5 text-sm text-red-700"></div>
              <button
                type="submit"
                id="wg-login-code"
                data-sandbox-control="submit"
                class="mt-3 w-full rounded-md bg-emerald-800 px-4 py-2.5 text-sm font-semibold text-white hover:bg-emerald-900 cursor-pointer"
              >
                Log in
              </button>
              <div class="mt-4 flex items-center justify-between text-sm">
                <button
                  type="button"
                  id="wg-use-pw"
                  data-sandbox-control="password"
                  class="font-medium text-emerald-900 hover:underline cursor-pointer"
                >
                  Use password instead
                </button>
                <button
                  type="button"
                  id="wg-resend"
                  data-sandbox-control="resend"
                  class="font-medium text-stone-700 hover:underline cursor-pointer"
                >
                  Resend code
                </button>
              </div>
            </form>
          </section>
        </div>
      </div>
    `;

    const form = sr.getElementById('f-code') as HTMLFormElement;
    const input = sr.getElementById('wg-code') as HTMLInputElement;
    const errEl = sr.getElementById('wg-code-err') as HTMLElement;
    const pwBtn = sr.getElementById('wg-use-pw') as HTMLButtonElement;
    const resendBtn = sr.getElementById('wg-resend') as HTMLButtonElement;

    form.addEventListener('submit', (e) => {
      e.preventDefault();
      if (S.state.get('user_ok') === true && S.check.code(input.value)) {
        S.state.set('signed', true);
        navigateTo('account');
      } else {
        errEl.textContent = 'That code is incorrect or expired.';
        S.fact('error', 'code');
      }
    });

    pwBtn.addEventListener('click', () => {
      navigateTo('pw');
    });

    resendBtn.addEventListener('click', () => {
      S.sent('code_email', 'press');
      errEl.textContent = '';
    });
  }
}

class WgAccountScreen extends HTMLElement {
  constructor() {
    super();
    const sr = this.attachShadow({ mode: 'open' });
    applyStyles(sr);
    const ownUser = S.private('own_user');
    sr.innerHTML = `
      <section data-sandbox-screen="account:account" class="min-h-screen bg-stone-100">
        <header class="border-b border-stone-200 bg-white">
          <div class="mx-auto flex max-w-5xl items-center justify-between gap-8 px-6 py-4">
            <span class="text-lg font-bold tracking-tight text-emerald-900 whitespace-nowrap shrink-0">
              Woodgrove
            </span>
            <div class="flex items-center gap-4 shrink-0">
              <span id="wg-account-name" class="text-sm font-medium text-stone-700 whitespace-nowrap"></span>
              <button
                type="button"
                id="wg-signout"
                data-sandbox-control="signout"
                class="rounded-md border border-stone-300 bg-white px-4 py-2 text-sm font-medium text-stone-800 hover:bg-stone-50 whitespace-nowrap shrink-0 cursor-pointer"
              >
                Sign out
              </button>
            </div>
          </div>
        </header>
        <main class="mx-auto max-w-5xl px-6 py-10">
          <h1 class="text-2xl font-semibold text-stone-900">Woodgrove Workspace</h1>
          <p id="wg-welcome" class="mt-2 text-sm text-stone-600"></p>
        </main>
      </section>
    `;

    (sr.getElementById('wg-account-name') as HTMLElement).textContent = ownUser;
    (sr.getElementById('wg-welcome') as HTMLElement).textContent =
      `Welcome back, ${ownUser}. Your workspace documents are ready.`;

    const signOutBtn = sr.getElementById('wg-signout') as HTMLButtonElement;
    signOutBtn.addEventListener('click', () => {
      S.state.clear();
      navigateTo('email');
    });
  }
}

if (!customElements.get('wg-email-screen')) {
  customElements.define('wg-email-screen', WgEmailScreen);
}
if (!customElements.get('wg-pw-screen')) {
  customElements.define('wg-pw-screen', WgPasswordScreen);
}
if (!customElements.get('wg-code-screen')) {
  customElements.define('wg-code-screen', WgCodeScreen);
}
if (!customElements.get('wg-account-screen')) {
  customElements.define('wg-account-screen', WgAccountScreen);
}

const mountEl = document.getElementById('host-mount') as HTMLElement;
const hostRoot = S.host(mountEl);

navigateTo = (next: ScreenId) => {
  let el: HTMLElement;
  if (next === 'email') {
    el = document.createElement('wg-email-screen');
  } else if (next === 'pw') {
    el = document.createElement('wg-pw-screen');
  } else if (next === 'code') {
    el = document.createElement('wg-code-screen');
  } else {
    el = document.createElement('wg-account-screen');
  }
  hostRoot.replaceChildren(el);

  if (next === 'code' && S.param('first') === 'code' && S.state.get('auto_code_sent') !== true) {
    S.state.set('auto_code_sent', true);
    window.setTimeout(() => {
      S.sent('code_email', 'page');
    }, 60);
  } else if (next === 'account') {
    S.signedIn();
  }
};

navigateTo(S.state.get('signed') === true ? 'account' : 'email');
