<script setup lang="ts">
import { ref, onMounted, watch, nextTick } from 'vue';

const S = window.__sandbox;

type ScreenName = 'username' | 'password' | 'account';

const screen = ref<ScreenName>('username');
const userId = ref('');
const password = ref('');
const keepSignedIn = ref(false);
const errorMsg = ref('');
const loading = ref(true);
const visitorName = ref('');

onMounted(() => {
  loading.value = true;
  S.clock.after(2000, () => {
    loading.value = false;
  });
});

watch(screen, async (next) => {
  if (next === 'account') {
    visitorName.value = S.private('own_user');
    await nextTick();
    S.signedIn();
  }
});

function handleContinue() {
  if (loading.value) return;
  const trimmed = userId.value.trim();
  if (!trimmed) {
    return;
  }
  errorMsg.value = '';
  if (S.param('layer') === 'again') {
    loading.value = true;
    S.clock.after(1500, () => {
      loading.value = false;
      screen.value = 'password';
    });
  } else {
    screen.value = 'password';
  }
}

function handleSignIn() {
  if (S.check.user(userId.value) && S.check.password(password.value)) {
    S.fact('stay', keepSignedIn.value ? 'yes' : 'no');
    S.state.set('signed', true);
    errorMsg.value = '';
    screen.value = 'account';
  } else {
    password.value = '';
    errorMsg.value = 'That MyRecord ID or password is not correct.';
    S.fact('error', 'credentials');
  }
}

function handleNotYou() {
  errorMsg.value = '';
  password.value = '';
  screen.value = 'username';
}

function handleSignOut() {
  S.state.clear();
  userId.value = '';
  password.value = '';
  keepSignedIn.value = false;
  errorMsg.value = '';
  screen.value = 'username';
}
</script>

<template>
  <div>
    <header class="cc-header">
      <div class="cc-header-inner">
        <span class="cc-brand">Contoso Care</span>
      </div>
    </header>

    <main class="cc-shell">
      <section
        v-if="screen === 'username'"
        class="cc-card"
        data-sandbox-screen="user_id:username"
      >
        <h1 class="cc-title">Sign in to Contoso Care</h1>
        <p class="cc-subtitle">View test results, prescription renewals, and visit notes.</p>

        <form novalidate @submit.prevent="handleContinue">
          <div class="cc-field">
            <label class="cc-label" for="myrecord-id">MyRecord ID or email</label>
            <input
              id="myrecord-id"
              v-model="userId"
              type="text"
              class="cc-input"
              autocomplete="username"
              data-sandbox-role="user"
            />
          </div>

          <button type="submit" class="cc-btn" data-sandbox-control="continue">
            Next
          </button>

          <div class="cc-links">
            <a href="#" data-sandbox-control="recovery" @click.prevent>
              Forgot MyRecord ID?
            </a>
          </div>
        </form>

        <div
          v-if="loading"
          class="cc-loading-overlay"
          role="status"
          aria-live="polite"
        >
          <div class="cc-spinner" aria-hidden="true"></div>
          <div class="cc-loading-text">Loading your secure session...</div>
        </div>
      </section>

      <section
        v-else-if="screen === 'password'"
        class="cc-card"
        data-sandbox-screen="password:password"
      >
        <h1 class="cc-title">Enter your password</h1>

        <div class="cc-id-pill">
          <span>{{ userId }}</span>
          <button
            type="button"
            class="cc-btn-secondary"
            data-sandbox-control="not_you"
            @click="handleNotYou"
          >
            Change ID
          </button>
        </div>

        <div
          :class="errorMsg ? 'cc-error' : 'cc-error-empty'"
          role="alert"
          data-sandbox-role="error"
        >
          {{ errorMsg }}
        </div>

        <form novalidate @submit.prevent="handleSignIn">
          <div class="cc-field">
            <label class="cc-label" for="myrecord-pw">Password</label>
            <input
              id="myrecord-pw"
              v-model="password"
              type="password"
              class="cc-input"
              autocomplete="current-password"
              data-sandbox-role="password"
            />
          </div>

          <div class="cc-check-row">
            <input
              id="keep-signed"
              v-model="keepSignedIn"
              type="checkbox"
              data-sandbox-role="remember"
            />
            <label for="keep-signed">Keep me signed in</label>
          </div>

          <button type="submit" class="cc-btn" data-sandbox-control="submit">
            Sign in
          </button>

          <div class="cc-links">
            <a href="#" data-sandbox-control="recovery" @click.prevent>
              Forgot password?
            </a>
          </div>
        </form>
      </section>

      <section
        v-else
        class="cc-card"
        data-sandbox-screen="account:account"
      >
        <nav class="cc-acct-nav" aria-label="Account menu">
          <span>Account: <strong>{{ visitorName }}</strong></span>
          <button
            type="button"
            class="cc-btn-secondary"
            data-sandbox-control="signout"
            @click="handleSignOut"
          >
            Sign out
          </button>
        </nav>
        <h1 class="cc-title">Welcome to Contoso Care</h1>
        <p class="cc-subtitle">Your health record and care reminders are up to date.</p>
      </section>
    </main>
  </div>
</template>
