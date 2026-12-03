# PROCURATOR Sign-In Sandbox — Batch 1

A deterministic, zero-network local sign-in testbed that reproduces real-world authentication mechanics—shadow DOM boundaries, cross-origin redirects, multi-step verification, consent screens, and React/Vue controlled inputs—so a password vault's typing driver can be verified safely against invented accounts. Batch 1 delivers the reference fixture (`sfx-community`) alongside the next five catalog fixtures (`sfx-store-entry` through `react-identifier-first`), paired with a strictly isolated local preview workbench and automated `fixtures.json` manifest generation.

## User Review & Confirmed Decisions

> [!IMPORTANT]
> Approved with the following confirmed engineering constraints:

- **All Fixture Pages & Frames Are Build Entries**: Every `.html` file recursively discovered under `f/` (including iframe widgets such as `f/sfx-community/frcapi.com/widget.html`) is registered as a Rollup HTML entry so `npm run build` emits each page and frame at its exact relative path under `dist/f/...`.
- **Real Modal Dialog Semantics on `sfx-store-entry`**: *How would you like to shop?* uses genuine modal semantics (`role="dialog"` + `aria-modal="true"`). *Login now* navigates via `location.href` to `${SANDBOX.B}/f/sfx-community/login?captcha=auto`; *Delivery*, *Pickup*, and *Confirm* update page state only and never navigate; header *Sign In / Register* has no `href`.
- **Strict Workbench Isolation**: The root `/` workbench never injects scripts/styles into `/f/*`, registers no service worker, and emits nothing for `/done`, `/__report`, `/sandbox-config.js`, or `/sandbox-kit.js` beyond the preview static files in `public/` (`sandbox-kit.js` unchanged, `sandbox-config.js` preview defaults). Preview routing for `/done`, `/__report`, and extensionless `/f/<id>/*` paths lives exclusively in dev-only Vite middleware.
- **`sfdc-classic-verify` Defaults & Error Persistence**: *Remember me* (`data-sandbox-role="remember"`) starts unchecked; entering a wrong verification code keeps the `one-time-code` input on screen with *Invalid verification code*.
- **`entra-two-step` Step-1 Decoy & Report Ordering**: The off-screen decoy password input exists in the DOM on Step 1 only; *Don't show this again* starts unchecked; both *No* and *Yes* invoke `window.__sandbox.report('stay', ...)` strictly before `window.__sandbox.done()`.

---

## 1. Overview & Core Concept

- **What It Does**: Serves isolated, brand-neutral sign-in fixtures that faithfully mirror complex DOM and event-handling mechanics found in enterprise and retail identity systems, instrumented by the shared `sandbox-kit` script.
- **Target Audience / Persona**: Security and browser-automation engineers validating the PROCURATOR vault typing driver on `127.0.0.1` across two local origins (`A` and `B`), as well as developers manually inspecting fixture behavior in the preview browser.
- **Key Value**: Catches driver edge cases—synthetic/open shadow roots, controlled input value trackers, `.lazy` change listeners, off-screen decoy traps, cross-origin redirects, and forbidden consent/social buttons—deterministically without touching real websites or real credentials.

---

## 2. User Experience & Visual Design

### Key User Flows

1. **Preview Workbench & Variant Inspection**: Opening `/` in dev preview displays the Batch 1 catalog table (`sfx-community` through `react-identifier-first`), variant query launchers, preview `SANDBOX` values, and dev-captured `/__report` beacons—completely decoupled from `/f/*` production entries.
2. **Storefront-to-Community Hand-Off (`sfx-store-entry` → `sfx-community`)**: Opening the Northwind Grocers storefront presents a header with an href-less *Sign In / Register* control and an open `role="dialog" aria-modal="true"` modal (*How would you like to shop?*). *Delivery*, *Pickup*, and *Confirm* mutate local fulfillment state without navigating, while *Login now* sets `location.href` to `${SANDBOX.B}/f/sfx-community/login?captcha=auto`.
3. **Classic Two-Step Verification (`sfdc-classic-verify`)**: Signing in on Fabrikam CRM (with *Remember me* unchecked by default) swaps in-place to *Verify Your Identity* (*We sent a code to your email*), keeping the `one-time-code` box visible with *Invalid verification code* on mismatches and calling `done()` on `SANDBOX.code`.
4. **Cross-Origin OAuth Redirect & Consent (`oauth-consent`)**: Visiting origin `A` calls `location.replace` to origin `B`'s `/authorize` endpoint. Valid credentials transition to *Crm Connector wants to access your account* with a forbidden *Allow* button (`done()`) and a *Deny* button (*Access denied*).
5. **Identifier-First with Step-1-Only Decoy & KMSI (`entra-two-step`)**: Tailspin Identity Step 1 mounts the username box, *Create one!* link, and off-screen decoy password box. Advancing to Step 2 unmounts the decoy and shows *Enter password*; Step 3 shows *Stay signed in?* with an unchecked *Don't show this again* box, calling `__sandbox.report('stay', 'no'|'yes')` before `done()`.
6. **Framework-Controlled Two-Step SPA (`react-identifier-first`)**: Woodgrove Portal mounts React controlled inputs by default or Vue 3 `v-model.lazy` when `?framework=vue-lazy` is passed, keeping *Continue* disabled until state is populated and placing a show/hide password toggle immediately after the password box on Screen 2.

### Visual Identity & Theme

- **Aesthetic Direction**: Utilitarian developer workbench at `/`; brand-neutral, structurally faithful enterprise/retail sign-in pages across `/f/*` using invented organizations (*Northwind Grocers*, *Fabrikam CRM*, *Tailspin Identity*, *Woodgrove Portal*).
- **Color Palette & Mood**: High-contrast neutral slate surfaces (`#F8FAFC` / `#FFFFFF`), `1px` hairline borders (`#E2E8F0`), deep slate text (`#0F172A`), and text-paired semantic alerts (`#DC2626`).
- **Typography & Hierarchy**: System-native UI font stacks (`system-ui`, `-apple-system`, `sans-serif`) and `ui-monospace` (`tabular-nums`), guaranteeing zero external font or CDN requests.

---

## 3. Key Product Decisions & Trade-Offs

- **Decision 1: Recursive HTML Entry Discovery Under `f/`**
  - *Chosen Approach*: Automatically discover every `.html` file under `f/**` (both top-level fixture entries and nested iframe pages like `frcapi.com/widget.html`) in `rollupOptions.input`, preserving unbundled `/sandbox-config.js` and `/sandbox-kit.js` script tags first in `<head>`.
  - *Why*: Ensures every fixture page and iframe widget is emitted at its exact relative path in `dist/f/...` without manual list drift across future batches.

- **Decision 2: Dev-Only Harness Emulation Middleware**
  - *Chosen Approach*: Implement `/done`, `/__report`, and extensionless `/f/<id>/*` fallback inside Vite's `configureServer` hook only.
  - *Why*: Lets engineers test full sign-in and beacon flows in preview while keeping `dist/` clean for `run_sandbox.cjs`.

- **Decision 3: Bundled React 19 & Vue 3 Compiler-Included Runtime**
  - *Chosen Approach*: Bundle React 19 and Vue 3 (`vue/dist/vue.esm-bundler.js`) locally inside `react-identifier-first`.
  - *Why*: Exercises genuine React `onChange` value tracking and genuine Vue `v-model.lazy` directive compilation offline.

---

## 4. Technical Architecture & Data Strategy

### Architecture & Component Diagram

```text
┌──────────────────────────────────────────────────────────────────────────────┐
│                Dev Preview Middleware (Vite configureServer ONLY)            │
│  • Rewrites extensionless /f/<id>/* subpaths to /f/<id>/index.html           │
│  • Captures POST /__report beacons & renders GET /done in dev preview        │
│  • Production dist/ leaves /done & /__report exclusively to run_sandbox.cjs  │
└───────────────┬──────────────────────────────────────────────┬───────────────┘
                │                                              │
                ▼                                              ▼
┌───────────────────────────────┐      ┌───────────────────────────────────────┐
│   Root Workbench (Preview /)  │      │   Standalone HTML Entries (f/**/*.html)│
│  • Strictly isolated to /     │      │  • Every page & iframe is a build     │
│  • No SW, no /f/* injection   │      │    input emitted to dist/f/...        │
│  • Launches fixture variants  │      │  • Emits dist/fixtures.json at build  │
└───────────────────────────────┘      └───────────────────┬───────────────────┘
                                                           │
        ┌──────────────────────────┬───────────────────────┼───────────────────────┐
        ▼                          ▼                       ▼                       ▼
┌───────────────────┐  ┌───────────────────────┐  ┌─────────────────┐  ┌───────────────────────┐
│ Shadow & Store    │  │ Classic & OAuth       │  │ Decoy & Multi   │  │ Controlled SPA        │
│ • sfx-community   │  │ • sfdc-classic-verify │  │ • entra-two-step│  │ • react-identifier-   │
│   + frcapi/widget │  │   (Unchecked remember │  │   (Step-1 decoy │  │   first               │
│ • sfx-store-entry │  │    → persistent OTP)  │  │    → Password   │  │   (React onChange OR  │
│   (aria-modal → B)│  │ • oauth-consent       │  │    → report+done│  │    Vue 3 v-model.lazy)│
└───────────────────┘  └───────────────────────┘  └─────────────────┘  └───────────────────────┘
```
