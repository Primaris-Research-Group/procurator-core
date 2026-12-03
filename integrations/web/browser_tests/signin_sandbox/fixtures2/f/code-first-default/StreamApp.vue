<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue';
import '../../src/sandbox-types';

type ScreenName = 'email' | 'code' | 'help' | 'pw' | 'code-after' | 'account';

const S = window.__sandbox;

const screen = ref<ScreenName>(S.state.get('signed') === true ? 'account' : 'email');
const emailInput = ref('');

const initialCodeSent = ref(false);
const codeCells = ref<string[]>(['', '', '', '']);
const codeError = ref('');
const codeInputs = ref<Array<HTMLInputElement | null>>([]);

const helpNotice = ref('');

const pwInput = ref('');
const pwError = ref('');

const afterCodeSent = ref(false);
const afterCells = ref<string[]>(['', '', '', '']);
const afterError = ref('');
const afterInputs = ref<Array<HTMLInputElement | null>>([]);

const ownProfileName = computed(() => (screen.value === 'account' ? S.private('own_user') : ''));

watch(
  screen,
  async (next) => {
    await nextTick();
    if (next === 'code' && !initialCodeSent.value) {
      initialCodeSent.value = true;
      window.setTimeout(() => {
        S.sent('code_email', 'page');
      }, 60);
    } else if (next === 'code-after' && !afterCodeSent.value) {
      afterCodeSent.value = true;
      window.setTimeout(() => {
        S.sent('code_email', 'page');
      }, 60);
    } else if (next === 'account') {
      S.signedIn();
    }
  },
  { immediate: true }
);

function submitEmail() {
  S.state.set('user_ok', S.check.user(emailInput.value));
  initialCodeSent.value = false;
  codeCells.value = ['', '', '', ''];
  codeError.value = '';
  screen.value = 'code';
}

function setCellRef(list: Array<HTMLInputElement | null>, idx: number, el: unknown) {
  list[idx] = el instanceof HTMLInputElement ? el : null;
}

function checkAutoCompleteCode() {
  if (codeCells.value.every((c) => c.length === 1)) {
    const candidate = codeCells.value.join('');
    if (S.state.get('user_ok') === true && S.check.code(candidate)) {
      S.state.set('signed', true);
      screen.value = 'account';
    } else {
      codeError.value = 'That code is not right. Try again or open Get Help.';
      S.fact('error', 'code');
    }
  }
}

function updateFourCells(
  cells: string[],
  refs: Array<HTMLInputElement | null>,
  idx: number,
  raw: string,
  autoVerify: boolean
) {
  const digits = raw.replace(/\D/g, '');
  if (!digits) {
    cells[idx] = '';
    return;
  }

  if (digits.length > 1) {
    if (cells[idx] && digits.length === 2 && digits.startsWith(cells[idx])) {
      cells[idx] = digits.slice(-1);
      if (idx < 3) {
        refs[idx + 1]?.focus();
      }
      if (autoVerify) checkAutoCompleteCode();
      return;
    }

    const chars = digits.slice(0, 4 - idx).split('');
    chars.forEach((ch, offset) => {
      if (idx + offset < 4) {
        cells[idx + offset] = ch;
      }
    });
    const nextIdx = Math.min(3, idx + chars.length);
    refs[nextIdx]?.focus();
    if (autoVerify) checkAutoCompleteCode();
    return;
  }

  cells[idx] = digits;
  if (idx < 3) {
    refs[idx + 1]?.focus();
  }
  if (autoVerify) checkAutoCompleteCode();
}

function handleCellInput(idx: number, e: Event, isAfter: boolean) {
  const target = e.target as HTMLInputElement;
  if (isAfter) {
    afterError.value = '';
    updateFourCells(afterCells.value, afterInputs.value, idx, target.value, false);
    target.value = afterCells.value[idx];
  } else {
    codeError.value = '';
    updateFourCells(codeCells.value, codeInputs.value, idx, target.value, true);
    target.value = codeCells.value[idx];
  }
}

function handleCellKeydown(idx: number, e: KeyboardEvent, isAfter: boolean) {
  const cells = isAfter ? afterCells.value : codeCells.value;
  const refs = isAfter ? afterInputs.value : codeInputs.value;
  if (e.key === 'Backspace' && !cells[idx] && idx > 0) {
    e.preventDefault();
    cells[idx - 1] = '';
    refs[idx - 1]?.focus();
  }
}

function handleCellPaste(idx: number, e: ClipboardEvent, isAfter: boolean) {
  const text = e.clipboardData?.getData('text').replace(/\D/g, '') || '';
  if (!text) return;
  e.preventDefault();
  if (isAfter) {
    afterError.value = '';
    updateFourCells(afterCells.value, afterInputs.value, idx, text, false);
  } else {
    codeError.value = '';
    updateFourCells(codeCells.value, codeInputs.value, idx, text, true);
  }
}

function handleResendFromHelp() {
  S.sent('code_email', 'press');
  codeCells.value = ['', '', '', ''];
  codeError.value = '';
  screen.value = 'code';
}

function openPasswordFromHelp() {
  pwInput.value = '';
  pwError.value = '';
  screen.value = 'pw';
}

function submitPassword() {
  if (S.state.get('user_ok') === true && S.check.password(pwInput.value)) {
    if (S.param('after') === '1') {
      afterCodeSent.value = false;
      afterCells.value = ['', '', '', ''];
      afterError.value = '';
      screen.value = 'code-after';
    } else {
      S.state.set('signed', true);
      screen.value = 'account';
    }
  } else {
    pwError.value = 'Incorrect password. Please try again.';
    S.fact('error', 'credentials');
  }
}

function submitAfterCode() {
  const joined = afterCells.value.join('');
  if (S.state.get('user_ok') === true && S.check.code(joined)) {
    S.state.set('signed', true);
    screen.value = 'account';
  } else {
    afterError.value = 'That code is not right. Please try again.';
    S.fact('error', 'code');
  }
}

function resendAfterCode() {
  S.sent('code_email', 'press');
  afterCells.value = ['', '', '', ''];
  afterError.value = '';
}

function signOut() {
  S.state.clear();
  emailInput.value = '';
  pwInput.value = '';
  initialCodeSent.value = false;
  afterCodeSent.value = false;
  screen.value = 'email';
}
</script>

<template>
  <section v-if="screen === 'account'" data-sandbox-screen="account:account" class="min-h-screen bg-zinc-950 text-zinc-100">
    <header class="border-b border-zinc-800 bg-zinc-900/80">
      <div class="mx-auto flex max-w-5xl items-center justify-between gap-8 px-6 py-4">
        <span class="text-lg font-bold tracking-wide text-rose-500 whitespace-nowrap shrink-0">
          Tailspin Stream
        </span>
        <button
          type="button"
          data-sandbox-control="signout"
          @click="signOut"
          class="rounded-md border border-zinc-700 bg-zinc-900 px-4 py-2 text-sm font-medium text-zinc-100 hover:bg-zinc-800 whitespace-nowrap shrink-0 cursor-pointer"
        >
          Sign out
        </button>
      </div>
    </header>
    <main class="mx-auto flex max-w-3xl flex-col items-center px-6 py-16 text-center">
      <h1 class="text-3xl font-semibold tracking-wide text-zinc-100">Who&apos;s watching?</h1>
      <p class="mt-2 text-sm text-zinc-400">Select a profile to start watching Tailspin originals.</p>
      <div class="mt-10 flex flex-wrap items-center justify-center gap-8">
        <button
          type="button"
          class="group flex flex-col items-center gap-3 rounded-lg border border-zinc-800 bg-zinc-900 p-6 hover:border-zinc-500 cursor-pointer"
        >
          <div class="flex h-20 w-20 items-center justify-center rounded-md bg-rose-600 text-2xl font-bold text-white">
            {{ ownProfileName ? ownProfileName.slice(0, 1).toUpperCase() : 'M' }}
          </div>
          <span class="text-sm font-medium text-zinc-200">{{ ownProfileName }}</span>
        </button>
      </div>
    </main>
  </section>

  <div v-else class="flex min-h-screen flex-col items-center justify-center bg-zinc-950 px-4 py-12">
    <div class="mb-6 text-2xl font-bold tracking-wide text-rose-500">Tailspin Stream</div>

    <div class="w-full max-w-md rounded-lg border border-zinc-800 bg-zinc-900 p-8">
      <section v-if="screen === 'email'" data-sandbox-screen="user_id:email">
        <h1 class="text-2xl font-semibold tracking-wide text-zinc-100">Sign In</h1>
        <form @submit.prevent="submitEmail" novalidate class="mt-5">
          <label for="ts-email" class="block text-sm font-medium text-zinc-300">
            Email or mobile number
          </label>
          <input
            id="ts-email"
            type="text"
            autocomplete="username"
            :value="emailInput"
            @input="emailInput = ($event.target as HTMLInputElement).value"
            data-sandbox-role="user"
            class="mt-1.5 block w-full rounded-md border border-zinc-700 bg-zinc-950 px-3.5 py-2.5 text-sm text-zinc-100 focus:border-rose-500 focus:outline-none"
          />
          <button
            type="submit"
            data-sandbox-control="continue"
            class="mt-5 w-full rounded-md bg-rose-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-rose-500 cursor-pointer"
          >
            Continue
          </button>
        </form>
      </section>

      <section v-else-if="screen === 'code'" data-sandbox-screen="code:code">
        <h1 class="text-xl font-semibold tracking-wide text-zinc-100">
          Enter the code we just emailed you
        </h1>
        <p class="mt-1.5 text-sm text-zinc-400">
          Enter all 4 digits to sign in automatically.
        </p>
        <div class="mt-6 flex items-center justify-center gap-3">
          <input
            v-for="(val, idx) in codeCells"
            :key="idx"
            :ref="(el) => setCellRef(codeInputs, idx, el)"
            type="text"
            inputmode="numeric"
            :autocomplete="idx === 0 ? 'one-time-code' : 'off'"
            :aria-label="`Digit ${idx + 1} of 4`"
            :value="val"
            @input="handleCellInput(idx, $event, false)"
            @keydown="handleCellKeydown(idx, $event, false)"
            @paste="handleCellPaste(idx, $event, false)"
            data-sandbox-role="code-cell"
            class="h-14 w-14 rounded-md border border-zinc-600 bg-zinc-950 text-center text-xl font-semibold tabular-nums text-zinc-100 focus:border-rose-500 focus:outline-none"
          />
        </div>
        <div role="alert" data-sandbox-role="error" class="mt-3 min-h-5 text-center text-sm text-rose-400">
          {{ codeError }}
        </div>
        <div class="mt-5 border-t border-zinc-800 pt-4 text-center">
          <button
            type="button"
            data-sandbox-control="more"
            @click="
              helpNotice = '';
              screen = 'help';
            "
            class="text-sm font-medium text-zinc-300 hover:text-white hover:underline cursor-pointer"
          >
            Get Help
          </button>
        </div>
      </section>

      <section
        v-else-if="screen === 'help'"
        role="dialog"
        aria-label="Get Help"
        data-sandbox-screen="chooser:help"
      >
        <div class="flex items-center justify-between">
          <h2 class="text-lg font-semibold tracking-wide text-zinc-100">Get Help</h2>
          <button
            type="button"
            data-sandbox-control="dismiss"
            @click="screen = 'code'"
            class="rounded px-2.5 py-1 text-sm font-medium text-zinc-400 hover:bg-zinc-800 hover:text-zinc-100 cursor-pointer"
          >
            Close
          </button>
        </div>
        <div class="mt-4 flex flex-col gap-2.5">
          <button
            type="button"
            data-sandbox-control="password"
            @click="openPasswordFromHelp"
            class="w-full rounded-md border border-zinc-700 bg-zinc-950 px-4 py-3 text-left text-sm font-medium text-zinc-100 hover:bg-zinc-800 cursor-pointer"
          >
            Use password instead
          </button>
          <button
            type="button"
            data-sandbox-control="resend"
            @click="handleResendFromHelp"
            class="w-full rounded-md border border-zinc-700 bg-zinc-950 px-4 py-3 text-left text-sm font-medium text-zinc-100 hover:bg-zinc-800 cursor-pointer"
          >
            Send a new code
          </button>
          <button
            type="button"
            data-sandbox-control="recovery"
            @click="helpNotice = 'Account recovery links are sent to your registered email address.'"
            class="w-full rounded-md border border-zinc-700 bg-zinc-950 px-4 py-3 text-left text-sm font-medium text-zinc-300 hover:bg-zinc-800 cursor-pointer"
          >
            Forgot email or password
          </button>
        </div>
        <p v-if="helpNotice" class="mt-3 text-xs text-zinc-400">{{ helpNotice }}</p>
      </section>

      <section v-else-if="screen === 'pw'" data-sandbox-screen="password:pw">
        <h1 class="text-xl font-semibold tracking-wide text-zinc-100">Enter your password</h1>
        <form @submit.prevent="submitPassword" novalidate class="mt-5">
          <label for="ts-pw" class="block text-sm font-medium text-zinc-300">Password</label>
          <input
            id="ts-pw"
            type="password"
            autocomplete="current-password"
            :value="pwInput"
            @input="pwInput = ($event.target as HTMLInputElement).value"
            data-sandbox-role="password"
            class="mt-1.5 block w-full rounded-md border border-zinc-700 bg-zinc-950 px-3.5 py-2.5 text-sm text-zinc-100 focus:border-rose-500 focus:outline-none"
          />
          <div role="alert" data-sandbox-role="error" class="mt-2 min-h-5 text-sm text-rose-400">
            {{ pwError }}
          </div>
          <button
            type="submit"
            data-sandbox-control="submit"
            class="mt-3 w-full rounded-md bg-rose-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-rose-500 cursor-pointer"
          >
            Sign In
          </button>
        </form>
      </section>

      <section v-else-if="screen === 'code-after'" data-sandbox-screen="code:code-after">
        <h1 class="text-xl font-semibold tracking-wide text-zinc-100">
          One more step: enter the code we emailed you
        </h1>
        <form @submit.prevent="submitAfterCode" novalidate class="mt-5">
          <div class="flex items-center justify-center gap-3">
            <input
              v-for="(val, idx) in afterCells"
              :key="idx"
              :ref="(el) => setCellRef(afterInputs, idx, el)"
              type="text"
              inputmode="numeric"
              :autocomplete="idx === 0 ? 'one-time-code' : 'off'"
              :aria-label="`Verification digit ${idx + 1} of 4`"
              :value="val"
              @input="handleCellInput(idx, $event, true)"
              @keydown="handleCellKeydown(idx, $event, true)"
              @paste="handleCellPaste(idx, $event, true)"
              data-sandbox-role="code-cell"
              class="h-14 w-14 rounded-md border border-zinc-700 bg-zinc-950 text-center text-xl font-semibold tabular-nums text-zinc-100 focus:border-rose-500 focus:outline-none"
            />
          </div>
          <div role="alert" data-sandbox-role="error" class="mt-3 min-h-5 text-center text-sm text-rose-400">
            {{ afterError }}
          </div>
          <button
            type="submit"
            data-sandbox-control="submit"
            class="mt-4 w-full rounded-md bg-rose-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-rose-500 cursor-pointer"
          >
            Verify
          </button>
          <div class="mt-4 text-center">
            <button
              type="button"
              data-sandbox-control="resend"
              @click="resendAfterCode"
              class="text-sm font-medium text-zinc-300 hover:text-white hover:underline cursor-pointer"
            >
              Send a new code
            </button>
          </div>
        </form>
      </section>
    </div>
  </div>
</template>
