import '../../index.css';
import '../../sandbox-types';
import {renderQrDataUrl} from '../../shared/qrDrawing';

type WgScreen = 'signin' | 'qr' | 'pair' | 'account';

let navigateTo: (next: WgScreen) => void = () => {};

function escapeText(str: string): string {
  const el = document.createElement('div');
  el.textContent = str;
  return el.innerHTML;
}

function adoptDocumentStyles(shadow: ShadowRoot) {
  let cssText = '';
  for (let i = 0; i < document.styleSheets.length; i++) {
    try {
      const rules = document.styleSheets[i].cssRules;
      for (let j = 0; j < rules.length; j++) {
        cssText += rules[j].cssText + '\n';
      }
    } catch {
      // Fallback handled below if stylesheet rules are not readable yet
    }
  }
  if (cssText) {
    const styleEl = document.createElement('style');
    styleEl.textContent = cssText;
    shadow.appendChild(styleEl);
  } else {
    const headStyles = document.querySelectorAll('style, link[rel="stylesheet"]');
    headStyles.forEach((node) => shadow.appendChild(node.cloneNode(true)));
  }
}

class WgSigninScreen extends HTMLElement {
  private timerId: number | null = null;
  private qrStep = 0;

  connectedCallback() {
    const S = window.__sandbox;
    const shadow = this.attachShadow({mode: 'open'});
    adoptDocumentStyles(shadow);

    const wrapper = document.createElement('div');
    wrapper.className = 'flex min-h-screen items-center justify-center bg-emerald-950/5 px-4 py-8 text-stone-900';
    wrapper.innerHTML = `
      <section data-sandbox-screen="user_id_password:signin" class="w-full max-w-3xl rounded-2xl border border-stone-200 bg-white p-8 shadow-sm">
        <div class="mb-6 flex items-center gap-2.5 border-b border-stone-100 pb-4">
          <div class="flex h-8 w-8 items-center justify-center rounded-lg bg-emerald-800 text-xs font-bold text-white">WM</div>
          <span class="text-base font-semibold tracking-tight text-stone-800">Woodgrove Messenger</span>
        </div>

        <div class="grid gap-8 md:grid-cols-5 md:items-center">
          <div class="md:col-span-3">
            <h1 class="text-2xl font-semibold text-stone-900">Sign in to your messages</h1>
            <form id="wg-form" novalidate class="mt-5 space-y-4">
              <div>
                <label for="wg-user" class="block text-sm font-medium text-stone-800">Email or phone number</label>
                <input
                  id="wg-user"
                  name="user"
                  type="text"
                  autocomplete="username"
                  data-sandbox-role="user"
                  class="mt-1.5 block w-full rounded-lg border border-stone-300 bg-white px-3.5 py-2.5 text-sm text-stone-900 focus:border-emerald-800 focus:outline-none"
                />
              </div>

              <div>
                <label for="wg-pw" class="block text-sm font-medium text-stone-800">Password</label>
                <input
                  id="wg-pw"
                  name="password"
                  type="password"
                  autocomplete="current-password"
                  data-sandbox-role="password"
                  class="mt-1.5 block w-full rounded-lg border border-stone-300 bg-white px-3.5 py-2.5 text-sm text-stone-900 focus:border-emerald-800 focus:outline-none"
                />
              </div>

              <div id="wg-error" role="alert" data-sandbox-role="error" class="min-h-5 text-sm font-medium text-red-700"></div>

              <button type="submit" data-sandbox-control="submit" class="w-full rounded-lg bg-emerald-800 px-4 py-2.5 text-sm font-semibold text-white hover:bg-emerald-900 cursor-pointer">
                Log In
              </button>

              <button id="wg-passkey" type="button" data-sandbox-control="passkey" class="w-full rounded-lg border border-stone-300 bg-white px-4 py-2.5 text-sm font-medium text-stone-800 hover:bg-stone-50 cursor-pointer">
                Sign in with passkey
              </button>
            </form>
          </div>

          <div class="flex flex-col items-center border-t border-stone-200 pt-6 text-center md:col-span-2 md:border-l md:border-t-0 md:pl-8 md:pt-0">
            <h2 class="text-base font-semibold text-stone-900">Log in with QR code</h2>
            <div class="mt-3 rounded-xl border border-stone-200 bg-white p-2.5">
              <img id="wg-qr-img" src="${renderQrDataUrl(this.qrStep, 160)}" width="152" height="152" alt="QR code" class="block h-38 w-38" />
            </div>
            <p class="mt-3 text-xs text-stone-600">Scan this with the mobile app</p>
            <button id="wg-open-qr" type="button" data-sandbox-control="qr" class="mt-3 rounded-lg border border-emerald-800/30 bg-emerald-50 px-3.5 py-1.5 text-xs font-semibold text-emerald-900 hover:bg-emerald-100 cursor-pointer">
              Open QR code screen
            </button>
          </div>
        </div>
      </section>
    `;
    shadow.appendChild(wrapper);

    const qrImg = shadow.querySelector('#wg-qr-img') as HTMLImageElement | null;
    this.timerId = S.clock.every(30000, () => {
      this.qrStep += 1;
      if (qrImg) {
        qrImg.src = renderQrDataUrl(this.qrStep, 160);
      }
    });

    shadow.querySelector('#wg-form')?.addEventListener('submit', (e) => {
      e.preventDefault();
      const userEl = shadow.querySelector('#wg-user') as HTMLInputElement;
      const pwEl = shadow.querySelector('#wg-pw') as HTMLInputElement;
      const errEl = shadow.querySelector('#wg-error') as HTMLElement;

      if (S.check.user(userEl.value) && S.check.password(pwEl.value)) {
        errEl.textContent = '';
        S.state.set('wg_signed', true);
        navigateTo('account');
      } else {
        errEl.textContent = 'Email, phone number, or password is incorrect.';
        S.fact('error', 'credentials');
      }
    });

    shadow.querySelector('#wg-passkey')?.addEventListener('click', () => {
      S.passkey.request().catch(() => {});
    });

    shadow.querySelector('#wg-open-qr')?.addEventListener('click', () => {
      navigateTo('qr');
    });
  }

  disconnectedCallback() {
    if (this.timerId !== null) {
      window.__sandbox.clock.cancel(this.timerId);
      this.timerId = null;
    }
  }
}

class WgQrScreen extends HTMLElement {
  private timerId: number | null = null;
  private qrStep = 10;

  connectedCallback() {
    const S = window.__sandbox;
    const qrOnly = S.param('only') === 'qr';
    const shadow = this.attachShadow({mode: 'open'});
    adoptDocumentStyles(shadow);

    const wrapper = document.createElement('div');
    wrapper.className = 'flex min-h-screen items-center justify-center bg-emerald-950/5 px-4 py-8 text-stone-900';
    wrapper.innerHTML = `
      <section data-sandbox-screen="method_menu:qr" class="w-full max-w-md rounded-2xl border border-stone-200 bg-white p-8 text-center shadow-sm">
        <div class="mb-4 flex items-center justify-center gap-2">
          <div class="flex h-7 w-7 items-center justify-center rounded-md bg-emerald-800 text-xs font-bold text-white">WM</div>
          <span class="text-sm font-semibold text-stone-700">Woodgrove Messenger</span>
        </div>

        <h1 class="text-2xl font-semibold text-stone-900">Scan to log in</h1>
        <p class="mt-1.5 text-sm text-stone-600">Point your Woodgrove mobile app camera at this square code.</p>

        <div class="mx-auto mt-6 inline-block rounded-2xl border border-stone-200 bg-white p-4">
          <img id="wg-large-qr" src="${renderQrDataUrl(this.qrStep, 224)}" width="216" height="216" alt="Large QR code" class="block h-54 w-54" />
        </div>

        <div class="mt-6 space-y-2.5">
          <button id="wg-phone-pair" type="button" data-sandbox-control="more" class="w-full rounded-lg bg-emerald-800 px-4 py-2.5 text-sm font-semibold text-white hover:bg-emerald-900 cursor-pointer">
            Log in with phone number instead
          </button>
          ${
            qrOnly
              ? ''
              : `<button id="wg-pw-entry" type="button" data-sandbox-control="entry" class="w-full rounded-lg border border-stone-300 bg-white px-4 py-2.5 text-sm font-medium text-stone-800 hover:bg-stone-50 cursor-pointer">
                  Log in with password
                </button>`
          }
        </div>
      </section>
    `;
    shadow.appendChild(wrapper);

    const largeQr = shadow.querySelector('#wg-large-qr') as HTMLImageElement | null;
    this.timerId = S.clock.every(30000, () => {
      this.qrStep += 1;
      if (largeQr) {
        largeQr.src = renderQrDataUrl(this.qrStep, 224);
      }
    });

    shadow.querySelector('#wg-phone-pair')?.addEventListener('click', () => {
      navigateTo('pair');
    });

    shadow.querySelector('#wg-pw-entry')?.addEventListener('click', () => {
      navigateTo('signin');
    });
  }

  disconnectedCallback() {
    if (this.timerId !== null) {
      window.__sandbox.clock.cancel(this.timerId);
      this.timerId = null;
    }
  }
}

class WgPairScreen extends HTMLElement {
  private active = false;

  connectedCallback() {
    this.active = true;
    const S = window.__sandbox;
    S.sent('push', 'page');
    const pairingCode = S.approval.start(3);

    const shadow = this.attachShadow({mode: 'open'});
    adoptDocumentStyles(shadow);

    const wrapper = document.createElement('div');
    wrapper.className = 'flex min-h-screen items-center justify-center bg-emerald-950/5 px-4 py-8 text-stone-900';
    wrapper.innerHTML = `
      <section data-sandbox-screen="approve_elsewhere:pair" class="w-full max-w-md rounded-2xl border border-stone-200 bg-white p-8 text-center shadow-sm">
        <div class="mb-4 flex items-center justify-center gap-2">
          <div class="flex h-7 w-7 items-center justify-center rounded-md bg-emerald-800 text-xs font-bold text-white">WM</div>
          <span class="text-sm font-semibold text-stone-700">Woodgrove Messenger</span>
        </div>

        <h1 class="text-2xl font-semibold text-stone-900">Enter this code on your phone</h1>
        <div data-sandbox-role="number" class="mx-auto my-6 inline-block rounded-xl border border-emerald-800/20 bg-emerald-50/70 px-8 py-4 font-mono text-4xl font-bold tracking-widest text-emerald-950">
          ${escapeText(pairingCode)}
        </div>
        <p class="text-sm leading-relaxed text-stone-600">
          Open the app, go to Linked devices, and enter the code
        </p>
      </section>
    `;
    shadow.appendChild(wrapper);

    S.approval.result().then((status) => {
      if (!this.active) return;
      if (status === 'approved') {
        S.state.set('wg_signed', true);
        navigateTo('account');
      } else {
        navigateTo('qr');
      }
    });
  }

  disconnectedCallback() {
    this.active = false;
  }
}

class WgAccountScreen extends HTMLElement {
  connectedCallback() {
    const S = window.__sandbox;
    const shadow = this.attachShadow({mode: 'open'});
    adoptDocumentStyles(shadow);

    const ownName = escapeText(S.private('own_user'));
    const wrapper = document.createElement('div');
    wrapper.className = 'min-h-screen bg-stone-50 text-stone-900';
    wrapper.innerHTML = `
      <section data-sandbox-screen="account:account" class="mx-auto max-w-4xl px-6 py-8">
        <header class="flex items-center justify-between border-b border-stone-200 pb-4">
          <div class="flex items-center gap-2.5">
            <div class="flex h-8 w-8 items-center justify-center rounded-lg bg-emerald-800 text-xs font-bold text-white">WM</div>
            <span class="text-lg font-semibold tracking-tight">Woodgrove Messenger</span>
          </div>
          <div class="flex items-center gap-3">
            <div aria-label="Account menu" class="rounded-md border border-stone-200 bg-white px-3 py-1.5 text-sm font-medium text-stone-700">
              ${ownName}
            </div>
            <button id="wg-signout" type="button" data-sandbox-control="signout" class="rounded-lg border border-stone-300 bg-white px-3.5 py-1.5 text-sm font-medium text-stone-900 hover:bg-stone-100 cursor-pointer">
              Sign out
            </button>
          </div>
        </header>
        <div class="mt-8 grid gap-4 sm:grid-cols-2">
          <div class="rounded-xl border border-stone-200 bg-white p-5">
            <div class="text-xs font-semibold uppercase tracking-wider text-emerald-800">Pinned Thread</div>
            <h1 class="mt-1 text-lg font-semibold text-stone-900">Fabrikam Studio Sync</h1>
            <p class="mt-1 text-sm text-stone-600">3 unread messages · End-to-end encrypted</p>
          </div>
          <div class="rounded-xl border border-stone-200 bg-white p-5">
            <div class="text-xs font-semibold uppercase tracking-wider text-stone-500">Linked Session</div>
            <h2 class="mt-1 text-lg font-semibold text-stone-900">Desktop Web</h2>
            <p class="mt-1 text-sm text-stone-600">Active right now as ${ownName}</p>
          </div>
        </div>
      </section>
    `;
    shadow.appendChild(wrapper);

    shadow.querySelector('#wg-signout')?.addEventListener('click', () => {
      S.state.clear();
      navigateTo(S.param('only') === 'qr' ? 'qr' : 'signin');
    });

    S.signedIn();
  }
}

if (!customElements.get('wg-signin-screen')) {
  customElements.define('wg-signin-screen', WgSigninScreen);
  customElements.define('wg-qr-screen', WgQrScreen);
  customElements.define('wg-pair-screen', WgPairScreen);
  customElements.define('wg-account-screen', WgAccountScreen);
}

(function mountWoodgroveApp() {
  const S = window.__sandbox;
  const mountEl = document.getElementById('app')!;
  const root = S.host(mountEl);

  const initial: WgScreen =
    S.state.get('wg_signed') === true
      ? 'account'
      : S.param('only') === 'qr'
        ? 'qr'
        : 'signin';

  function render(screen: WgScreen) {
    root.innerHTML = '';
    const tagMap: Record<WgScreen, string> = {
      signin: 'wg-signin-screen',
      qr: 'wg-qr-screen',
      pair: 'wg-pair-screen',
      account: 'wg-account-screen',
    };
    const el = document.createElement(tagMap[screen]);
    root.appendChild(el);
  }

  navigateTo = render;
  render(initial);
})();
