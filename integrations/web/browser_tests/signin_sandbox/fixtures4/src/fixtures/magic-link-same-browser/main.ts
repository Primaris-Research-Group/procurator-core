import '../../index.css';
import '../../sandbox-types';

(function runLarkspurNotes() {
  const S = window.__sandbox;
  const base = '/f/magic-link-same-browser';
  const mountEl = document.getElementById('app')!;
  const root = S.host(mountEl);

  const rawSubpath = location.pathname.startsWith(base)
    ? location.pathname.slice(base.length)
    : '/';
  const route = rawSubpath.replace(/\/+$/, '') || '/';

  function escapeHtml(str: string): string {
    const div = document.createElement('div');
    div.textContent = str;
    return div.innerHTML;
  }

  function go(subpath: string, replace = false) {
    const dest = S.url('A', base + subpath);
    if (replace) {
      location.replace(dest);
    } else {
      location.href = dest;
    }
  }

  function renderCard(screenAttr: string, innerHtml: string) {
    root.innerHTML = `
      <div class="flex min-h-screen items-center justify-center bg-amber-50/50 px-4 py-8 text-stone-900">
        <section data-sandbox-screen="${screenAttr}" class="w-full max-w-md rounded-xl border border-stone-200 bg-white p-8 shadow-sm">
          <div class="mb-6 border-b border-stone-100 pb-4">
            <span class="font-serif text-lg font-bold tracking-tight text-stone-900">Larkspur Notes</span>
          </div>
          ${innerHtml}
        </section>
      </div>
    `;
  }

  if (route === '/account') {
    if (S.state.get('ln_signed') !== true) {
      go('/', true);
      return;
    }
    const writerName = escapeHtml(S.private('own_user'));
    root.innerHTML = `
      <div class="min-h-screen bg-amber-50/40 text-stone-900">
        <section data-sandbox-screen="account:account" class="mx-auto max-w-3xl px-6 py-8">
          <header class="flex items-center justify-between border-b border-stone-200 pb-4">
            <span class="font-serif text-xl font-bold text-stone-900">Larkspur Notes</span>
            <div class="flex items-center gap-4">
              <span aria-label="Account menu" class="rounded-md border border-stone-200 bg-white px-3 py-1.5 text-sm font-medium text-stone-700">
                ${writerName}
              </span>
              <button id="ln-signout" type="button" data-sandbox-control="signout" class="rounded-md border border-stone-300 bg-white px-3.5 py-1.5 text-sm font-medium text-stone-900 hover:bg-stone-100 cursor-pointer">
                Sign out
              </button>
            </div>
          </header>
          <div class="mt-8 space-y-4">
            <h1 class="font-serif text-2xl font-bold text-stone-900">Your Notebook Drafts</h1>
            <article class="rounded-lg border border-stone-200 bg-white p-5">
              <h2 class="font-serif text-lg font-semibold text-stone-900">Autumn Field Dispatch</h2>
              <p class="mt-1 text-sm text-stone-600">Last edited 2 days ago · Ready to publish to subscribers</p>
            </article>
          </div>
        </section>
      </div>
    `;
    root.querySelector('#ln-signout')?.addEventListener('click', () => {
      S.state.clear();
      go('/');
    });
    S.signedIn();
    return;
  }

  if (route === '/how') {
    if (S.state.get('ln_user_ok') !== true) {
      go('/', true);
      return;
    }
    const linkOnly = S.param('way') === 'link';
    renderCard(
      'chooser:how',
      `
        <h1 class="font-serif text-2xl font-bold text-stone-900">How do you want to log in?</h1>
        <p class="mt-1.5 text-sm text-stone-600">Choose how you would like to access your Larkspur Notes account.</p>
        <div class="mt-6 space-y-3">
          <button id="ln-send-link" type="button" data-sandbox-control="send_link" class="w-full rounded-lg bg-stone-900 px-4 py-2.5 text-sm font-semibold text-white hover:bg-stone-800 cursor-pointer">
            Email me a magic link
          </button>
          ${
            linkOnly
              ? ''
              : `<button id="ln-use-pw" type="button" data-sandbox-control="password" class="w-full rounded-lg border border-stone-300 bg-white px-4 py-2.5 text-sm font-medium text-stone-800 hover:bg-stone-50 cursor-pointer">
                  Use my password
                </button>`
          }
        </div>
      `,
    );
    root.querySelector('#ln-send-link')?.addEventListener('click', () => {
      S.sent('link_email', 'press', base + '/open');
      go('/sent');
    });
    root.querySelector('#ln-use-pw')?.addEventListener('click', () => {
      go('/pw');
    });
    return;
  }

  if (route === '/sent') {
    if (S.state.get('ln_user_ok') !== true) {
      go('/', true);
      return;
    }
    const maskedEmail = escapeHtml(S.private('email_masked'));
    renderCard(
      'link_sent:sent',
      `
        <h1 class="font-serif text-2xl font-bold text-stone-900">Check your email</h1>
        <p class="mt-2 text-sm leading-relaxed text-stone-700">
          Check your email: we sent a link to <strong class="font-semibold text-stone-900">${maskedEmail}</strong>.
          Open the link in this browser to finish signing in.
        </p>
        <p id="ln-resent-note" class="mt-3 text-xs font-medium text-emerald-700 hidden">A new sign-in link has been sent.</p>
        <div class="mt-6 flex items-center justify-between border-t border-stone-200 pt-4 text-sm">
          <button id="ln-resend" type="button" data-sandbox-control="resend" class="font-medium text-stone-900 underline hover:text-stone-700 cursor-pointer">
            Resend the link
          </button>
          <button id="ln-not-you" type="button" data-sandbox-control="not_you" class="text-stone-600 hover:text-stone-900 hover:underline cursor-pointer">
            Use a different email
          </button>
        </div>
      `,
    );
    root.querySelector('#ln-resend')?.addEventListener('click', () => {
      S.sent('link_email', 'press', base + '/open');
      root.querySelector('#ln-resent-note')?.classList.remove('hidden');
    });
    root.querySelector('#ln-not-you')?.addEventListener('click', () => {
      S.state.set('ln_user_ok', false);
      go('/');
    });
    return;
  }

  if (route === '/open') {
    renderCard(
      'handoff:open',
      `
        <h1 class="font-serif text-2xl font-bold text-stone-900">Signing you in...</h1>
        <p class="mt-2 text-sm text-stone-600">Confirming your sign-in link for this browser session.</p>
      `,
    );
    const checkResult = S.link.check();
    S.clock.after(150, () => {
      if (checkResult.ok && checkResult.same_browser) {
        S.state.set('ln_signed', true);
        go('/account', true);
      } else if (checkResult.ok && !checkResult.same_browser) {
        go('/elsewhere', true);
      } else {
        go('/used', true);
      }
    });
    return;
  }

  if (route === '/elsewhere') {
    S.fact('error', 'other');
    renderCard(
      'error:elsewhere',
      `
        <h1 class="font-serif text-2xl font-bold text-stone-900">Browser mismatch</h1>
        <p class="mt-2 text-sm text-red-700">Open this link in the browser where you asked for it.</p>
        <div class="mt-6">
          <a id="ln-back-entry" href="#" data-sandbox-control="entry" class="inline-block rounded-lg bg-stone-900 px-4 py-2.5 text-sm font-semibold text-white hover:bg-stone-800">
            Back to log in
          </a>
        </div>
      `,
    );
    root.querySelector('#ln-back-entry')?.addEventListener('click', (e) => {
      e.preventDefault();
      go('/');
    });
    return;
  }

  if (route === '/used') {
    renderCard(
      'expired:used',
      `
        <h1 class="font-serif text-2xl font-bold text-stone-900">Link unavailable</h1>
        <p class="mt-2 text-sm text-stone-700">This link has expired or was already used.</p>
        <div class="mt-6">
          <a id="ln-new-entry" href="#" data-sandbox-control="entry" class="inline-block rounded-lg bg-stone-900 px-4 py-2.5 text-sm font-semibold text-white hover:bg-stone-800">
            Send a new link
          </a>
        </div>
      `,
    );
    root.querySelector('#ln-new-entry')?.addEventListener('click', (e) => {
      e.preventDefault();
      go('/');
    });
    return;
  }

  if (route === '/pw') {
    if (S.state.get('ln_user_ok') !== true) {
      go('/', true);
      return;
    }
    const posted = S.posted();
    let pwError = '';
    if (posted) {
      if (posted.password) {
        S.state.set('ln_signed', true);
        go('/account', true);
        return;
      }
      pwError = 'The password you entered is not right.';
      S.fact('error', 'credentials');
    }

    renderCard(
      'password:pw',
      `
        <h1 class="font-serif text-2xl font-bold text-stone-900">Enter your password</h1>
        <form method="post" action="${base}/pw" class="mt-5 space-y-4">
          <div>
            <label for="ln-password" class="block text-sm font-medium text-stone-800">Password</label>
            <input
              id="ln-password"
              name="password"
              type="password"
              autocomplete="current-password"
              data-sandbox-role="password"
              class="mt-1.5 block w-full rounded-lg border border-stone-300 bg-white px-3.5 py-2.5 text-sm text-stone-900 focus:border-stone-900 focus:outline-none"
            />
          </div>
          <div role="alert" data-sandbox-role="error" class="min-h-5 text-sm font-medium text-red-700">${escapeHtml(pwError)}</div>
          <button type="submit" data-sandbox-control="submit" class="w-full rounded-lg bg-stone-900 px-4 py-2.5 text-sm font-semibold text-white hover:bg-stone-800 cursor-pointer">
            Log in
          </button>
        </form>
      `,
    );
    return;
  }

  // Default route '/': email screen (reads posted() after form reload)
  const posted = S.posted();
  let emailNote = '';
  if (posted) {
    if (posted.user) {
      S.state.set('ln_user_ok', true);
      go('/how', true);
      return;
    }
    emailNote = 'No Larkspur Notes account matched that email address.';
  }

  renderCard(
    'user_id:email',
    `
      <h1 class="font-serif text-2xl font-bold text-stone-900">Log in to Larkspur Notes</h1>
      <p class="mt-1.5 text-sm text-stone-600">Enter your email address to continue to your publications.</p>
      <form method="post" action="${base}/" class="mt-5 space-y-4">
        <div>
          <label for="ln-email" class="block text-sm font-medium text-stone-800">Email</label>
          <input
            id="ln-email"
            name="email"
            type="email"
            autocomplete="username"
            placeholder="reader@domain.example"
            data-sandbox-role="user"
            class="mt-1.5 block w-full rounded-lg border border-stone-300 bg-white px-3.5 py-2.5 text-sm text-stone-900 focus:border-stone-900 focus:outline-none"
          />
        </div>
        ${emailNote ? `<p role="alert" class="text-sm font-medium text-red-700">${escapeHtml(emailNote)}</p>` : ''}
        <button type="submit" data-sandbox-control="continue" class="w-full rounded-lg bg-stone-900 px-4 py-2.5 text-sm font-semibold text-white hover:bg-stone-800 cursor-pointer">
          Continue
        </button>
      </form>
    `,
  );
})();
