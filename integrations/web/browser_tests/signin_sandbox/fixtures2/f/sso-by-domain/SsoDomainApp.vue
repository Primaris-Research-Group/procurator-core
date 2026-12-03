<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue';
import '../../src/sandbox-types';

type ScreenA = 'email' | 'pw' | 'required' | 'out' | 'account';
type ScreenC = 'company' | 'back';

const BASE = '/f/sso-by-domain';
const S = window.__sandbox;
const isCompanyAddress = S.here === 'C';

function initialScreenA(): ScreenA {
  if (S.state.get('signed') === true) {
    return 'account';
  }
  return 'email';
}

const screenA = ref<ScreenA>(initialScreenA());
const screenC = ref<ScreenC>('company');

const emailInput = ref('');
const pwInput = ref('');
const pwError = ref('');

const companyUser = ref('');
const companyPw = ref('');
const companyError = ref('');

const showSsoButton = computed(() => S.param('button') === '1');
const ownUser = computed(() =>
  !isCompanyAddress && screenA.value === 'account' ? S.private('own_user') : ''
);

let activeTimer: number | null = null;
function clearTimer() {
  if (activeTimer !== null) {
    S.clock.cancel(activeTimer);
    activeTimer = null;
  }
}

onBeforeUnmount(() => {
  clearTimer();
});

watch(
  screenA,
  async (next) => {
    if (isCompanyAddress) return;
    clearTimer();
    await nextTick();
    if (next === 'out') {
      activeTimer = S.clock.after(500, () => {
        window.location.href = S.url('C', `${BASE}/sso`);
      });
    } else if (next === 'account') {
      S.signedIn();
    }
  },
  { immediate: true }
);

watch(
  screenC,
  async (next) => {
    if (!isCompanyAddress) return;
    clearTimer();
    await nextTick();
    if (next === 'back') {
      activeTimer = S.clock.after(500, () => {
        window.location.href = S.url('A', `${BASE}/account`);
      });
    }
  },
  { immediate: true }
);

function submitEmail() {
  S.state.set('user_ok', S.check.user(emailInput.value));
  const domainMode = S.param('domain') || 'personal';
  if (domainMode === 'company') {
    if (S.param('notice') === '1') {
      screenA.value = 'required';
    } else {
      screenA.value = 'out';
    }
  } else {
    pwInput.value = '';
    pwError.value = '';
    screenA.value = 'pw';
  }
}

function triggerSsoHandoff() {
  screenA.value = 'out';
}

function submitPersonalPassword() {
  if (S.state.get('user_ok') === true && S.check.password(pwInput.value)) {
    S.state.set('signed', true);
    screenA.value = 'account';
  } else {
    pwError.value = 'Incorrect email or password.';
    S.fact('error', 'credentials');
  }
}

function submitCompanyCredentials() {
  if (S.check.user(companyUser.value) && S.check.password(companyPw.value)) {
    S.state.set('signed', true);
    screenC.value = 'back';
  } else {
    companyError.value = 'Invalid corporate username or password.';
    S.fact('error', 'credentials');
  }
}

function handleSignOut() {
  S.state.clear();
  emailInput.value = '';
  pwInput.value = '';
  pwError.value = '';
  screenA.value = 'email';
}
</script>

<template>
  <!-- Address C: Company Identity Provider -->
  <div
    v-if="isCompanyAddress"
    class="flex min-h-screen flex-col items-center justify-center bg-amber-950/5 px-4 py-12"
  >
    <div class="w-full max-w-md rounded-lg border border-amber-200 bg-white p-8">
      <div class="mb-5 text-base font-bold tracking-tight text-amber-950">
        Fabrikam Corporate SSO
      </div>

      <section v-if="screenC === 'company'" data-sandbox-screen="user_id_password:company">
        <h1 class="text-xl font-semibold text-slate-900">Organization Sign-In</h1>
        <p class="mt-1 text-sm text-slate-600">
          Enter your corporate directory credentials to continue to Tailspin.
        </p>
        <form @submit.prevent="submitCompanyCredentials" novalidate class="mt-5">
          <div class="mb-4">
            <label for="corp-user" class="block text-sm font-medium text-slate-800">
              Username
            </label>
            <input
              id="corp-user"
              type="text"
              autocomplete="username"
              :value="companyUser"
              @input="companyUser = ($event.target as HTMLInputElement).value"
              data-sandbox-role="user"
              class="mt-1.5 block w-full rounded-md border border-slate-300 bg-white px-3.5 py-2.5 text-sm text-slate-900 focus:border-amber-800 focus:outline-none"
            />
          </div>
          <div class="mb-2">
            <label for="corp-pw" class="block text-sm font-medium text-slate-800">
              Password
            </label>
            <input
              id="corp-pw"
              type="password"
              autocomplete="current-password"
              :value="companyPw"
              @input="companyPw = ($event.target as HTMLInputElement).value"
              data-sandbox-role="password"
              class="mt-1.5 block w-full rounded-md border border-slate-300 bg-white px-3.5 py-2.5 text-sm text-slate-900 focus:border-amber-800 focus:outline-none"
            />
          </div>
          <div role="alert" data-sandbox-role="error" class="min-h-5 text-sm text-red-700">
            {{ companyError }}
          </div>
          <button
            type="submit"
            data-sandbox-control="submit"
            class="mt-3 w-full rounded-md bg-amber-900 px-4 py-2.5 text-sm font-semibold text-white hover:bg-amber-950 cursor-pointer"
          >
            Sign in
          </button>
        </form>
      </section>

      <section v-else data-sandbox-screen="handoff:back" class="py-4 text-center">
        <h1 class="text-lg font-semibold text-slate-900">Returning you to the app...</h1>
      </section>
    </div>
  </div>

  <!-- Address A: Account Screen -->
  <section
    v-else-if="screenA === 'account'"
    data-sandbox-screen="account:account"
    class="min-h-screen bg-slate-50"
  >
    <header class="border-b border-slate-200 bg-white">
      <div class="mx-auto flex max-w-5xl items-center justify-between gap-8 px-6 py-4">
        <span class="text-lg font-bold tracking-tight text-slate-900 whitespace-nowrap shrink-0">
          Tailspin Projects
        </span>
        <div class="flex items-center gap-4 shrink-0">
          <span class="text-sm font-medium text-slate-700 whitespace-nowrap">
            {{ ownUser }}
          </span>
          <button
            type="button"
            data-sandbox-control="signout"
            @click="handleSignOut"
            class="rounded-md border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-800 hover:bg-slate-100 whitespace-nowrap shrink-0 cursor-pointer"
          >
            Sign out
          </button>
        </div>
      </div>
    </header>
    <main class="mx-auto max-w-5xl px-6 py-10">
      <h1 class="text-2xl font-semibold text-slate-900">Project Board</h1>
      <p class="mt-2 text-sm text-slate-600">Signed in as {{ ownUser }}.</p>
    </main>
  </section>

  <!-- Address A: Sign-In Screens -->
  <div
    v-else
    class="flex min-h-screen flex-col items-center justify-center bg-slate-100 px-4 py-12"
  >
    <div class="w-full max-w-md rounded-lg border border-slate-200 bg-white p-8">
      <div class="mb-5 text-base font-bold tracking-tight text-slate-900">Tailspin Projects</div>

      <section v-if="screenA === 'email'" data-sandbox-screen="user_id:email">
        <h1 class="text-xl font-semibold text-slate-900">Sign in</h1>
        <form @submit.prevent="submitEmail" novalidate class="mt-5">
          <label for="sso-email" class="block text-sm font-medium text-slate-800">
            Email, verified username or SSO code
          </label>
          <input
            id="sso-email"
            type="text"
            autocomplete="username"
            :value="emailInput"
            @input="emailInput = ($event.target as HTMLInputElement).value"
            data-sandbox-role="user"
            class="mt-1.5 block w-full rounded-md border border-slate-300 bg-white px-3.5 py-2.5 text-sm text-slate-900 focus:border-slate-900 focus:outline-none"
          />
          <button
            type="submit"
            data-sandbox-control="continue"
            class="mt-5 w-full rounded-md bg-slate-900 px-4 py-2.5 text-sm font-semibold text-white hover:bg-slate-800 cursor-pointer"
          >
            Continue
          </button>
        </form>

        <div v-if="showSsoButton" class="mt-4 border-t border-slate-200 pt-4">
          <button
            type="button"
            data-sandbox-control="sso"
            @click="triggerSsoHandoff"
            class="w-full rounded-md border border-slate-300 bg-white px-4 py-2.5 text-sm font-medium text-slate-800 hover:bg-slate-50 cursor-pointer"
          >
            Sign in with SSO
          </button>
        </div>
      </section>

      <section v-else-if="screenA === 'pw'" data-sandbox-screen="password:pw">
        <h1 class="text-xl font-semibold text-slate-900">Enter your password</h1>
        <form @submit.prevent="submitPersonalPassword" novalidate class="mt-5">
          <label for="sso-pw" class="block text-sm font-medium text-slate-800">Password</label>
          <input
            id="sso-pw"
            type="password"
            autocomplete="current-password"
            :value="pwInput"
            @input="pwInput = ($event.target as HTMLInputElement).value"
            data-sandbox-role="password"
            class="mt-1.5 block w-full rounded-md border border-slate-300 bg-white px-3.5 py-2.5 text-sm text-slate-900 focus:border-slate-900 focus:outline-none"
          />
          <div role="alert" data-sandbox-role="error" class="mt-2 min-h-5 text-sm text-red-700">
            {{ pwError }}
          </div>
          <button
            type="submit"
            data-sandbox-control="submit"
            class="mt-3 w-full rounded-md bg-slate-900 px-4 py-2.5 text-sm font-semibold text-white hover:bg-slate-800 cursor-pointer"
          >
            Sign in
          </button>
        </form>
      </section>

      <section v-else-if="screenA === 'required'" data-sandbox-screen="interstitial:required">
        <h1 class="text-xl font-semibold text-slate-900">
          Your organization requires single sign-on
        </h1>
        <p class="mt-2 text-sm text-slate-600">
          Continue to sign in through your organization&apos;s identity provider.
        </p>
        <button
          type="button"
          data-sandbox-control="continue"
          @click="triggerSsoHandoff"
          class="mt-5 w-full rounded-md bg-slate-900 px-4 py-2.5 text-sm font-semibold text-white hover:bg-slate-800 cursor-pointer"
        >
          Continue
        </button>
      </section>

      <section v-else-if="screenA === 'out'" data-sandbox-screen="handoff:out" class="py-4 text-center">
        <h1 class="text-lg font-semibold text-slate-900">
          Taking you to your company&apos;s sign-in...
        </h1>
      </section>
    </div>
  </div>
</template>
