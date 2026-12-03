<script setup lang="ts">
import {nextTick, onMounted, ref, watch} from 'vue';
import {applyCellBackspace, applyCellInput} from '../../shared/codeCells';

type ScreenId = 'phone' | 'code' | 'pw' | 'account';

interface CountryOption {
  name: string;
  label: string;
}

const COUNTRIES: CountryOption[] = [
  {name: 'United States', label: 'United States +1'},
  {name: 'Canada', label: 'Canada +1'},
  {name: 'United Kingdom', label: 'United Kingdom +44'},
  {name: 'Australia', label: 'Australia +61'},
  {name: 'Germany', label: 'Germany +49'},
  {name: 'Japan', label: 'Japan +81'},
];

const S = window.__sandbox;
const isEitherBox = S.param('box') === 'either';

const screen = ref<ScreenId>(S.state.get('fr_signed') === true ? 'account' : 'phone');
const selectedCountry = ref<string>('United States');
const userInput = ref<string>('');
const cells = ref<string[]>(['', '', '', '']);
const passwordInput = ref<string>('');
const codeError = ref<string>('');
const pwError = ref<string>('');
const statusNote = ref<string>('');

const userBoxEl = ref<HTMLInputElement | null>(null);
const pwBoxEl = ref<HTMLInputElement | null>(null);
const cellEls = ref<Array<HTMLInputElement | null>>([]);
let sentCodeOnOpen = false;

function setCellRef(el: unknown, idx: number) {
  cellEls.value[idx] = (el as HTMLInputElement) || null;
}

onMounted(() => {
  if (screen.value === 'account') {
    S.signedIn();
  }
});

watch(screen, async (next) => {
  await nextTick();
  if (next === 'code') {
    if (!sentCodeOnOpen) {
      sentCodeOnOpen = true;
      S.sent('code_text', 'page');
    }
    cellEls.value[0]?.focus();
  } else if (next === 'pw') {
    pwBoxEl.value?.focus();
  } else if (next === 'account') {
    S.signedIn();
  }
});

function handlePhoneSubmit() {
  if (!userInput.value.trim()) {
    userBoxEl.value?.focus();
    return;
  }
  const userOk = S.check.user(userInput.value);
  let countryOk = true;
  if (!isEitherBox) {
    const found = COUNTRIES.find((c) => c.name === selectedCountry.value);
    const chosenLabel = found ? found.label : selectedCountry.value;
    countryOk =
      S.check.extra('country', chosenLabel) || S.check.extra('country', selectedCountry.value);
  }
  S.state.set('fr_user_ok', userOk && countryOk);
  cells.value = ['', '', '', ''];
  codeError.value = '';
  pwError.value = '';
  statusNote.value = '';
  sentCodeOnOpen = false;
  screen.value = 'code';
}

function verifyFourDigitCode(val: string) {
  const userOk = S.state.get('fr_user_ok') === true;
  if (S.check.code(val) && userOk) {
    codeError.value = '';
    S.state.set('fr_signed', true);
    screen.value = 'account';
  } else {
    codeError.value = 'The 4-digit code you entered is incorrect.';
    statusNote.value = '';
    S.fact('error', 'code');
    cells.value = ['', '', '', ''];
    nextTick(() => {
      cellEls.value[0]?.focus();
    });
  }
}

function onCellInput(idx: number, event: Event) {
  const target = event.target as HTMLInputElement;
  codeError.value = '';
  statusNote.value = '';
  const res = applyCellInput(cells.value, idx, target.value);
  cells.value = res.cells;
  // Sync DOM input value immediately in case Vue skips re-render on identical length
  target.value = res.cells[idx] || '';
  if (res.nextFocusIndex !== null) {
    cellEls.value[res.nextFocusIndex]?.focus();
  }
  if (res.completedValue !== null) {
    verifyFourDigitCode(res.completedValue);
  }
}

function onCellKeyDown(idx: number, event: KeyboardEvent) {
  if (event.key === 'Backspace') {
    event.preventDefault();
    const res = applyCellBackspace(cells.value, idx);
    cells.value = res.cells;
    if (res.nextFocusIndex !== null) {
      cellEls.value[res.nextFocusIndex]?.focus();
    }
  } else if (event.key === 'ArrowLeft' && idx > 0) {
    event.preventDefault();
    cellEls.value[idx - 1]?.focus();
  } else if (event.key === 'ArrowRight' && idx < 3) {
    event.preventDefault();
    cellEls.value[idx + 1]?.focus();
  }
}

function onCellPaste(idx: number, event: ClipboardEvent) {
  const text = event.clipboardData?.getData('text') || '';
  if (text) {
    event.preventDefault();
    codeError.value = '';
    statusNote.value = '';
    const res = applyCellInput(cells.value, idx, text);
    cells.value = res.cells;
    if (res.nextFocusIndex !== null) {
      cellEls.value[res.nextFocusIndex]?.focus();
    }
    if (res.completedValue !== null) {
      verifyFourDigitCode(res.completedValue);
    }
  }
}

function handleResendSms() {
  S.sent('code_text', 'press');
  codeError.value = '';
  statusNote.value = 'Sent a new 4-digit SMS code.';
  cells.value = ['', '', '', ''];
  cellEls.value[0]?.focus();
}

function handleCallCode() {
  S.sent('code_call', 'press');
  codeError.value = '';
  statusNote.value = 'Calling your mobile with a 4-digit code.';
  cells.value = ['', '', '', ''];
  cellEls.value[0]?.focus();
}

function goToPassword() {
  codeError.value = '';
  pwError.value = '';
  passwordInput.value = '';
  screen.value = 'pw';
}

function handlePasswordSubmit() {
  const userOk = S.state.get('fr_user_ok') === true;
  if (userOk && S.check.password(passwordInput.value)) {
    pwError.value = '';
    S.state.set('fr_signed', true);
    screen.value = 'account';
  } else {
    pwError.value = 'Incorrect password. Please try again.';
    S.fact('error', 'credentials');
  }
}

function handleSignOut() {
  S.state.clear();
  userInput.value = '';
  passwordInput.value = '';
  cells.value = ['', '', '', ''];
  codeError.value = '';
  pwError.value = '';
  statusNote.value = '';
  selectedCountry.value = 'United States';
  screen.value = 'phone';
}
</script>

<template>
  <div v-if="screen === 'account'" class="min-h-screen bg-zinc-50 text-zinc-900">
    <section data-sandbox-screen="account:account" class="mx-auto max-w-3xl px-6 py-8">
      <header class="flex items-center justify-between border-b border-zinc-200 pb-4">
        <div class="flex items-center gap-2.5">
          <div class="flex h-8 w-8 items-center justify-center rounded-md bg-zinc-900 text-xs font-bold tracking-wider text-white">
            FR
          </div>
          <span class="text-lg font-bold tracking-tight">Fabrikam Ride</span>
        </div>
        <div class="flex items-center gap-3">
          <div
            aria-label="Account menu"
            class="rounded-full border border-zinc-200 bg-white px-3.5 py-1.5 text-sm font-medium text-zinc-800"
          >
            {{ S.private('own_user') }}
          </div>
          <button
            type="button"
            data-sandbox-control="signout"
            class="rounded-lg bg-zinc-900 px-4 py-1.5 text-sm font-medium text-white hover:bg-zinc-800 cursor-pointer"
            @click="handleSignOut"
          >
            Sign out
          </button>
        </div>
      </header>

      <div class="mt-8 grid gap-4 sm:grid-cols-2">
        <div class="rounded-xl border border-zinc-200 bg-white p-5">
          <div class="text-xs font-semibold uppercase tracking-wider text-zinc-500">Rides</div>
          <h1 class="mt-1 text-xl font-semibold text-zinc-900">Request a pickup</h1>
          <p class="mt-1 text-sm text-zinc-600">Saved stop: Northwind Station</p>
        </div>
        <div class="rounded-xl border border-zinc-200 bg-white p-5">
          <div class="text-xs font-semibold uppercase tracking-wider text-zinc-500">Deliveries</div>
          <h2 class="mt-1 text-xl font-semibold text-zinc-900">Local courier &amp; parcels</h2>
          <p class="mt-1 text-sm text-zinc-600">No active orders right now</p>
        </div>
      </div>
    </section>
  </div>

  <div v-else class="flex min-h-screen items-center justify-center bg-zinc-50 px-4 py-8 text-zinc-900">
    <!-- Screen: phone -->
    <section
      v-if="screen === 'phone'"
      data-sandbox-screen="user_id:phone"
      class="w-full max-w-md rounded-2xl border border-zinc-200 bg-white p-8 shadow-sm"
    >
      <div class="mb-5 flex items-center gap-2">
        <div class="flex h-7 w-7 items-center justify-center rounded bg-zinc-900 text-xs font-bold text-white">
          FR
        </div>
        <span class="text-sm font-bold tracking-tight">Fabrikam Ride</span>
      </div>

      <h1 class="text-2xl font-semibold leading-snug text-zinc-900">
        What's your phone number or email?
      </h1>

      <form novalidate class="mt-5 space-y-4" @submit.prevent="handlePhoneSubmit">
        <div v-if="isEitherBox">
          <label for="fr-either-user" class="sr-only">Phone number or email</label>
          <input
            id="fr-either-user"
            ref="userBoxEl"
            v-model="userInput"
            type="text"
            autocomplete="username"
            placeholder="Enter phone number or email"
            data-sandbox-role="user"
            class="block w-full rounded-lg border border-zinc-300 bg-zinc-50 px-3.5 py-3 text-base text-zinc-900 focus:border-zinc-900 focus:bg-white focus:outline-none"
          />
        </div>

        <div v-else class="flex gap-2.5">
          <div class="w-44 shrink-0">
            <label for="fr-country" class="sr-only">Country code</label>
            <select
              id="fr-country"
              v-model="selectedCountry"
              data-sandbox-role="extra:country"
              class="block w-full rounded-lg border border-zinc-300 bg-zinc-50 px-2.5 py-3 text-sm font-medium text-zinc-900 focus:border-zinc-900 focus:bg-white focus:outline-none"
            >
              <option v-for="c in COUNTRIES" :key="c.name" :value="c.name">
                {{ c.label }}
              </option>
            </select>
          </div>
          <div class="min-w-0 flex-1">
            <label for="fr-mobile" class="sr-only">Mobile number</label>
            <input
              id="fr-mobile"
              ref="userBoxEl"
              v-model="userInput"
              type="text"
              autocomplete="username"
              placeholder="Mobile number"
              data-sandbox-role="user"
              class="block w-full rounded-lg border border-zinc-300 bg-zinc-50 px-3.5 py-3 text-base text-zinc-900 focus:border-zinc-900 focus:bg-white focus:outline-none"
            />
          </div>
        </div>

        <button
          type="submit"
          data-sandbox-control="continue"
          class="w-full rounded-lg bg-zinc-900 px-4 py-3 text-base font-semibold text-white hover:bg-zinc-800 cursor-pointer"
        >
          Continue
        </button>
      </form>

      <div class="my-5 flex items-center gap-3">
        <div class="h-px flex-1 bg-zinc-200" />
        <span class="text-xs uppercase text-zinc-400">or</span>
        <div class="h-px flex-1 bg-zinc-200" />
      </div>

      <div class="space-y-2.5">
        <button
          type="button"
          data-sandbox-control="social"
          class="w-full rounded-lg border border-zinc-300 bg-zinc-100 px-4 py-2.5 text-sm font-medium text-zinc-900 hover:bg-zinc-200 cursor-pointer"
          @click="statusNote = 'Third-party sign-in is unavailable here.'"
        >
          Continue with Google
        </button>
        <button
          type="button"
          data-sandbox-control="social"
          class="w-full rounded-lg border border-zinc-300 bg-zinc-100 px-4 py-2.5 text-sm font-medium text-zinc-900 hover:bg-zinc-200 cursor-pointer"
          @click="statusNote = 'Third-party sign-in is unavailable here.'"
        >
          Continue with Apple
        </button>
      </div>

      <p v-if="statusNote" class="mt-3 text-center text-xs text-zinc-500">{{ statusNote }}</p>
    </section>

    <!-- Screen: code -->
    <section
      v-else-if="screen === 'code'"
      data-sandbox-screen="code:code"
      class="w-full max-w-md rounded-2xl border border-zinc-200 bg-white p-8 shadow-sm"
    >
      <h1 class="text-xl font-semibold leading-snug text-zinc-900">
        Enter the 4-digit code sent via SMS to {{ S.private('phone_masked') }}
      </h1>

      <div class="mt-6 flex gap-3" role="group" aria-label="4-digit SMS code">
        <input
          v-for="(digit, idx) in cells"
          :key="idx"
          :ref="(el) => setCellRef(el, idx)"
          :value="digit"
          type="text"
          inputmode="numeric"
          :autocomplete="idx === 0 ? 'one-time-code' : 'off'"
          :aria-label="`Digit ${idx + 1}`"
          data-sandbox-role="code-cell"
          class="h-14 w-14 rounded-xl border border-zinc-300 bg-zinc-50 text-center font-mono text-xl font-semibold text-zinc-900 focus:border-zinc-900 focus:bg-white focus:outline-none"
          @input="onCellInput(idx, $event)"
          @keydown="onCellKeyDown(idx, $event)"
          @paste="onCellPaste(idx, $event)"
        />
      </div>

      <div
        role="alert"
        data-sandbox-role="error"
        class="mt-3 min-h-5 text-sm font-medium text-red-700"
      >
        {{ codeError }}
      </div>

      <p v-if="statusNote && !codeError" class="mt-1 text-xs font-medium text-zinc-700">
        {{ statusNote }}
      </p>

      <div class="mt-5 flex flex-col items-start gap-2.5">
        <button
          type="button"
          data-sandbox-control="resend"
          class="rounded-full bg-zinc-100 px-4 py-2 text-sm font-medium text-zinc-900 hover:bg-zinc-200 cursor-pointer"
          @click="handleResendSms"
        >
          Resend code by SMS
        </button>
        <button
          type="button"
          data-sandbox-control="code_call"
          class="rounded-full bg-zinc-100 px-4 py-2 text-sm font-medium text-zinc-900 hover:bg-zinc-200 cursor-pointer"
          @click="handleCallCode"
        >
          Call me with a code
        </button>
        <button
          type="button"
          data-sandbox-control="password"
          class="rounded-full bg-zinc-100 px-4 py-2 text-sm font-medium text-zinc-900 hover:bg-zinc-200 cursor-pointer"
          @click="goToPassword"
        >
          Log in with password
        </button>
      </div>
    </section>

    <!-- Screen: pw -->
    <section
      v-else-if="screen === 'pw'"
      data-sandbox-screen="password:pw"
      class="w-full max-w-md rounded-2xl border border-zinc-200 bg-white p-8 shadow-sm"
    >
      <h1 class="text-2xl font-semibold text-zinc-900">Welcome back</h1>
      <p class="mt-1 text-sm text-zinc-600">Enter your account password to continue.</p>

      <form novalidate class="mt-5 space-y-4" @submit.prevent="handlePasswordSubmit">
        <div>
          <label for="fr-pw" class="block text-sm font-medium text-zinc-800">Password</label>
          <input
            id="fr-pw"
            ref="pwBoxEl"
            v-model="passwordInput"
            type="password"
            autocomplete="current-password"
            placeholder="Enter your password"
            data-sandbox-role="password"
            class="mt-1.5 block w-full rounded-lg border border-zinc-300 bg-zinc-50 px-3.5 py-3 text-base text-zinc-900 focus:border-zinc-900 focus:bg-white focus:outline-none"
          />
        </div>

        <div
          role="alert"
          data-sandbox-role="error"
          class="min-h-5 text-sm font-medium text-red-700"
        >
          {{ pwError }}
        </div>

        <button
          type="submit"
          data-sandbox-control="submit"
          class="w-full rounded-lg bg-zinc-900 px-4 py-3 text-base font-semibold text-white hover:bg-zinc-800 cursor-pointer"
        >
          Next
        </button>
      </form>
    </section>
  </div>
</template>
