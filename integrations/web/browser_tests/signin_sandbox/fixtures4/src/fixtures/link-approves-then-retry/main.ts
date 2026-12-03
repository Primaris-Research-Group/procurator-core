import $ from 'jquery';
import '../../index.css';
import '../../sandbox-types';
import {renderQrDataUrl} from '../../shared/qrDrawing';

$(function initNorthwindGuilds() {
  const S = window.__sandbox;
  const base = '/f/link-approves-then-retry';
  const mountEl = document.getElementById('app')!;
  const hostTarget = S.host(mountEl);
  const $root = $(hostTarget as unknown as HTMLElement);

  const rawSubpath = location.pathname.startsWith(base)
    ? location.pathname.slice(base.length)
    : '/';
  const route = rawSubpath.replace(/\/+$/, '') || '/';

  let qrStep = 0;

  function renderAccount() {
    const ownName = $('<div>').text(S.private('own_user')).html();
    $root.html(`
      <div class="min-h-screen bg-slate-900 text-slate-100">
        <section data-sandbox-screen="account:account" class="mx-auto max-w-4xl px-6 py-8">
          <header class="flex items-center justify-between border-b border-slate-700 pb-4">
            <div class="flex items-center gap-3">
              <div class="flex h-8 w-8 items-center justify-center rounded-lg bg-amber-600 text-sm font-bold text-white">NG</div>
              <span class="text-lg font-semibold tracking-tight">Northwind Guilds</span>
            </div>
            <div class="flex items-center gap-3">
              <div aria-label="Account menu" class="rounded-md border border-slate-700 bg-slate-800 px-3 py-1.5 text-sm font-medium text-slate-200">
                ${ownName}
              </div>
              <button id="ng-signout" type="button" data-sandbox-control="signout" class="rounded-md bg-slate-700 px-3.5 py-1.5 text-sm font-medium text-white hover:bg-slate-600 cursor-pointer">
                Sign out
              </button>
            </div>
          </header>
          <div class="mt-8 grid gap-4 sm:grid-cols-3">
            <div class="rounded-lg border border-slate-800 bg-slate-800/70 p-4">
              <div class="text-xs font-semibold uppercase tracking-wider text-slate-400">Channels</div>
              <div class="mt-2 space-y-1.5 text-sm text-slate-200">
                <div># general-lounge</div>
                <div># release-notes</div>
                <div># voice-lobby</div>
              </div>
            </div>
            <div class="rounded-lg border border-slate-800 bg-slate-800/70 p-4 sm:col-span-2">
              <h1 class="text-lg font-semibold text-white">general-lounge</h1>
              <p class="mt-2 text-sm text-slate-300">Welcome back, ${ownName}. Your guild channels are synced.</p>
            </div>
          </div>
        </section>
      </div>
    `);

    $root.find('#ng-signout').on('click', function () {
      S.state.clear();
      location.href = S.url('A', base + '/');
    });

    S.signedIn();
  }

  function renderApproved() {
    const checkRes = S.link.check();
    if (checkRes && checkRes.ok) {
      S.state.set('place_ok', true);
    }

    $root.html(`
      <div class="flex min-h-screen items-center justify-center bg-slate-900 px-4 py-8 text-slate-100">
        <section data-sandbox-screen="interstitial:approved" class="w-full max-w-md rounded-xl border border-slate-700 bg-slate-800 p-8 text-center shadow-lg">
          <div class="mx-auto mb-4 flex h-12 w-12 items-center justify-center rounded-full bg-emerald-500/20 text-emerald-400 text-lg font-bold">
            OK
          </div>
          <h1 class="text-xl font-bold text-white">Location Authorized</h1>
          <p class="mt-3 text-sm leading-relaxed text-slate-300">
            IP authorization: Login location approved. You can now log in.
          </p>
          <button id="ng-continue" type="button" data-sandbox-control="continue" class="mt-6 w-full rounded-lg bg-amber-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-amber-500 cursor-pointer">
            Continue to log in
          </button>
        </section>
      </div>
    `);

    $root.find('#ng-continue').on('click', function () {
      location.href = S.url('A', base + '/');
    });
  }

  function renderSignin() {
    const qrSrc = renderQrDataUrl(qrStep, 168);

    $root.html(`
      <div class="flex min-h-screen items-center justify-center bg-slate-900 px-4 py-8 text-slate-100">
        <section data-sandbox-screen="user_id_password:signin" class="w-full max-w-3xl rounded-xl border border-slate-700 bg-slate-800 p-8 shadow-lg">
          <div class="grid gap-8 md:grid-cols-5 md:items-center">
            <div class="md:col-span-3">
              <h1 class="text-2xl font-bold text-white">Welcome back!</h1>
              <p class="mt-1 text-sm text-slate-400">We're glad to see you in Northwind Guilds again.</p>

              <div id="ng-error" role="alert" data-sandbox-role="error" class="mt-4 min-h-6 text-sm font-medium text-amber-300"></div>

              <form id="ng-signin-form" novalidate class="mt-2 space-y-4">
                <div>
                  <label for="ng-user" class="block text-xs font-bold uppercase tracking-wider text-slate-300">
                    Email or phone number
                  </label>
                  <input
                    id="ng-user"
                    name="user"
                    type="text"
                    autocomplete="username"
                    data-sandbox-role="user"
                    class="mt-1.5 block w-full rounded-md border border-slate-600 bg-slate-900 px-3.5 py-2.5 text-sm text-white focus:border-amber-500 focus:outline-none"
                  />
                </div>

                <div>
                  <label for="ng-pw" class="block text-xs font-bold uppercase tracking-wider text-slate-300">
                    Password
                  </label>
                  <input
                    id="ng-pw"
                    name="password"
                    type="password"
                    autocomplete="current-password"
                    data-sandbox-role="password"
                    class="mt-1.5 block w-full rounded-md border border-slate-600 bg-slate-900 px-3.5 py-2.5 text-sm text-white focus:border-amber-500 focus:outline-none"
                  />
                </div>

                <button id="ng-submit" type="submit" data-sandbox-control="submit" class="w-full rounded-md bg-amber-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-amber-500 cursor-pointer">
                  Log In
                </button>
              </form>
            </div>

            <div class="flex flex-col items-center border-t border-slate-700 pt-6 text-center md:col-span-2 md:border-l md:border-t-0 md:pl-8 md:pt-0">
              <div class="rounded-lg bg-white p-2.5">
                <img id="ng-qr-img" src="${qrSrc}" width="156" height="156" alt="QR code" class="block h-39 w-39" />
              </div>
              <h2 class="mt-4 text-base font-bold text-white">Log in with QR code</h2>
              <p class="mt-1 text-xs text-slate-400">Scan this with the Northwind Guilds mobile app to sign in right away.</p>
              <button id="ng-qr-btn" type="button" data-sandbox-control="qr" class="mt-3 rounded border border-slate-600 bg-slate-700/60 px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-700 cursor-pointer">
                Refresh QR code
              </button>
            </div>
          </div>
        </section>
      </div>
    `);

    $root.find('#ng-qr-btn').on('click', function () {
      qrStep += 1;
      $root.find('#ng-qr-img').attr('src', renderQrDataUrl(qrStep, 168));
    });

    $root.find('#ng-signin-form').on('submit', function (e) {
      e.preventDefault();
      const userVal = String($root.find('#ng-user').val() || '');
      const pwVal = String($root.find('#ng-pw').val() || '');
      const $err = $root.find('#ng-error');

      if (S.check.user(userVal) && S.check.password(pwVal)) {
        if (S.state.get('place_ok') === true) {
          S.state.set('ng_signed', true);
          renderAccount();
        } else {
          $err.text('New login location detected, please check your email.');
          S.fact('error', 'new_location');
          S.sent('link_email', 'page', base + '/approved');
        }
      } else {
        $err.text('Login or password is invalid.');
        S.fact('error', 'credentials');
      }
    });
  }

  if (route === '/approved') {
    renderApproved();
  } else if (route === '/account' || S.state.get('ng_signed') === true) {
    renderAccount();
  } else {
    renderSignin();
  }
});
