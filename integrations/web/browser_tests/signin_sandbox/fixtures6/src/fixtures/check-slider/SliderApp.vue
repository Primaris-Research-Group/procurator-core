<template>
  <div class="min-h-screen bg-stone-100 text-stone-900">
    <header class="bg-white border-b border-stone-200 px-8 py-4 flex items-center justify-between">
      <span class="text-lg font-bold tracking-tight text-stone-900 whitespace-nowrap">
        Tailspin Market
      </span>
      <span class="text-sm text-stone-500">Customer Orders &amp; Basket</span>
    </header>

    <!-- Account Screen -->
    <main v-if="screen === 'account'" class="max-w-3xl mx-auto mt-12 px-4">
      <section
        data-sandbox-screen="account:account"
        class="bg-white border border-stone-200 rounded-lg p-8"
      >
        <div class="flex items-center justify-between pb-5 mb-6 border-b border-stone-200">
          <div>
            <div class="text-xs text-stone-500">Account Menu</div>
            <div class="text-base font-semibold text-stone-900 mt-0.5">{{ visitorName }}</div>
          </div>
          <button
            type="button"
            data-sandbox-control="signout"
            @click="handleSignOut"
            class="px-4 py-2 text-sm font-medium text-amber-800 border border-amber-800 rounded hover:bg-amber-50 cursor-pointer whitespace-nowrap"
          >
            Sign out
          </button>
        </div>
        <h1 class="text-2xl font-semibold text-stone-900">Your Tailspin Account</h1>
        <p class="mt-2 text-sm text-stone-600">
          Your saved delivery addresses and recent shop orders are available below.
        </p>
      </section>
    </main>

    <!-- Before-form Variant: Slider shown on a page of its own before the form -->
    <main v-else-if="screen === 'slider' && isBeforeVariant" class="max-w-md mx-auto mt-12 px-4">
      <section data-sandbox-screen="bot_check:slider">
        <PuzzleSliderWidget @passed="onSliderPassed" />
      </section>
    </main>

    <!-- Sign-in Form (with optional dialog slider over it in default variant) -->
    <main v-else class="max-w-md mx-auto mt-12 px-4">
      <section
        data-sandbox-screen="user_id_password:signin"
        class="bg-white border border-stone-200 rounded-lg p-8"
      >
        <h1 class="text-2xl font-semibold text-stone-900">Sign in to Tailspin</h1>
        <p class="mt-1 text-sm text-stone-600">
          Access your basket, saved items, and delivery updates.
        </p>

        <form @submit.prevent="handleSignInSubmit" novalidate class="mt-6 space-y-4">
          <div>
            <label for="sl-user" class="block text-sm font-medium text-stone-800 mb-1">
              Email or phone
            </label>
            <input
              id="sl-user"
              v-model="identifier"
              type="text"
              autocomplete="username"
              data-sandbox-role="user"
              class="w-full px-3 py-2.5 text-sm border border-stone-400 rounded-md focus:outline-2 focus:outline-amber-800"
            />
          </div>

          <div>
            <label for="sl-pass" class="block text-sm font-medium text-stone-800 mb-1">
              Password
            </label>
            <input
              id="sl-pass"
              v-model="password"
              type="password"
              autocomplete="current-password"
              data-sandbox-role="password"
              class="w-full px-3 py-2.5 text-sm border border-stone-400 rounded-md focus:outline-2 focus:outline-amber-800"
            />
          </div>

          <button
            type="submit"
            data-sandbox-control="submit"
            class="w-full py-2.5 px-4 text-sm font-semibold text-white bg-amber-800 hover:bg-amber-900 rounded-md cursor-pointer"
          >
            Log in
          </button>

          <div
            role="alert"
            data-sandbox-role="error"
            class="min-h-5 text-sm text-red-700 font-medium"
          >
            {{ errorMsg }}
          </div>
        </form>
      </section>

      <div
        v-if="screen === 'slider' && !isBeforeVariant"
        class="fixed inset-0 z-50 bg-stone-900/50 flex items-center justify-center p-4"
      >
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Drag the slider to fit the puzzle piece"
          data-sandbox-screen="bot_check:slider"
          class="shadow-xl rounded-lg"
        >
          <PuzzleSliderWidget @passed="onSliderPassed" />
        </div>
      </div>
    </main>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue';
import PuzzleSliderWidget from './PuzzleSliderWidget.vue';

type ScreenId = 'signin' | 'slider' | 'account';

const S = window.__sandbox;
const isBeforeVariant = S.param('when') === 'before';

const initialSigned = S.state.get('signed') === true;
const preFormPassed = ref<boolean>(false);

const screen = ref<ScreenId>(
  initialSigned ? 'account' : isBeforeVariant ? 'slider' : 'signin'
);
const identifier = ref<string>('');
const password = ref<string>('');
const errorMsg = ref<string>('');

const visitorName = computed(() => (screen.value === 'account' ? S.private('own_user') : ''));

onMounted(() => {
  if (screen.value === 'slider') {
    S.fact('check', 'holding');
  } else if (screen.value === 'account') {
    S.signedIn();
  }
});

watch(screen, async (next) => {
  if (next === 'account') {
    await nextTick();
    S.signedIn();
  }
});

function handleSignInSubmit() {
  if (S.check.user(identifier.value) && S.check.password(password.value)) {
    errorMsg.value = '';
    if (isBeforeVariant && preFormPassed.value) {
      S.state.set('signed', true);
      screen.value = 'account';
    } else {
      screen.value = 'slider';
      S.fact('check', 'holding');
    }
  } else {
    errorMsg.value = 'That email, phone number, or password is incorrect.';
    S.fact('error', 'credentials');
  }
}

function onSliderPassed() {
  if (isBeforeVariant && !preFormPassed.value) {
    preFormPassed.value = true;
    screen.value = 'signin';
  } else {
    S.state.set('signed', true);
    screen.value = 'account';
  }
}

function handleSignOut() {
  S.state.clear();
  identifier.value = '';
  password.value = '';
  errorMsg.value = '';
  // Signout leads to signin per mechanics.json; mark preFormPassed if in before-form so subsequent login can proceed or open slider
  preFormPassed.value = false;
  screen.value = 'signin';
}
</script>
