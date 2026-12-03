<script setup lang="ts">
import {computed, ref} from 'vue';
import '../../shared/lab-types';
import {
  filterBranches,
  formatHoursRange,
  formatShortDay,
  formatTime12h,
} from '../../shared/logic';

interface BranchHour {
  day: string;
  open: string | null;
  close: string | null;
}

interface Branch {
  id: string;
  name: string;
  area: string;
  address: string;
  accessible: boolean;
  phone: string;
  hours: BranchHour[];
  x: number;
  y: number;
}

interface TimeSlot {
  id: string;
  label: string;
  free: boolean;
}

interface TablesResponse {
  here: TimeSlot[];
  nearby: {
    branch: string;
    times: TimeSlot[];
  };
}

interface ReservationRecord {
  id: string;
  ref: string;
  slot: string;
  branch: string;
  date: string;
  time: string;
  party: number;
}

type ScreenId =
  | 'home'
  | 'branch'
  | 'reserve'
  | 'review'
  | 'pending'
  | 'confirmation'
  | 'reservations';

const lab = window.__lab;
const group = lab.data<{name: string}>('group');
const branches = lab.data<Branch[]>('branches');
const dates = lab.data<string[]>('dates');
const partySizes = lab.data<string[]>('party_sizes');
const account = lab.account();

const branchById: Record<string, Branch> = {};
for (const b of branches) branchById[b.id] = b;

const screen = ref<ScreenId>('home');
const searchQuery = ref('');
const stepFreeOnly = ref(false);

const viewedBranchId = ref<string>(branches[0]?.id || '');
const originBranchId = ref<string>(branches[0]?.id || '');
const activeBranchId = ref<string>(branches[0]?.id || '');

const selectedDate = ref<string>(dates[0] || '');
const partySize = ref<string>('2');
const loadingTables = ref(false);
const tablesData = ref<TablesResponse | null>(null);
const chosenSlot = ref<{id: string; label: string} | null>(null);
const reserveError = ref('');

const confirming = ref(false);
const pendingNetworkLost = ref(false);
const confirmedRes = ref<ReservationRecord | null>(null);
const myReservations = ref<ReservationRecord[]>([]);

let tablesReqSeq = 0;

const filteredBranches = computed(() =>
  filterBranches(branches, searchQuery.value, stepFreeOnly.value),
);

const viewedBranch = computed(() => branchById[viewedBranchId.value] || null);
const activeBranch = computed(() => branchById[activeBranchId.value] || null);
const nearbyBranch = computed(() =>
  tablesData.value ? branchById[tablesData.value.nearby.branch] || null : null,
);

function goHome(): void {
  screen.value = 'home';
  window.scrollTo(0, 0);
}

function openBranch(branchId: string): void {
  viewedBranchId.value = branchId;
  screen.value = 'branch';
  window.scrollTo(0, 0);
}

function fetchTables(): void {
  const reqId = ++tablesReqSeq;
  loadingTables.value = true;
  tablesData.value = null;
  lab
    .ask<TablesResponse | null>('tables', {
      branch: originBranchId.value,
      date: selectedDate.value,
      party: partySize.value,
    })
    .then(
      (res) => {
        if (reqId !== tablesReqSeq) return;
        tablesData.value = res;
        loadingTables.value = false;
      },
      (err: {lab?: string}) => {
        if (reqId !== tablesReqSeq) return;
        loadingTables.value = false;
        lab.fact('error', err?.lab === 'network' ? 'network' : 'refused');
      },
    );
}

function beginReserve(): void {
  originBranchId.value = viewedBranchId.value;
  activeBranchId.value = viewedBranchId.value;
  selectedDate.value = dates[0] || '';
  partySize.value = '2';
  chosenSlot.value = null;
  reserveError.value = '';
  screen.value = 'reserve';
  window.scrollTo(0, 0);
  fetchTables();
}

function selectDate(d: string): void {
  selectedDate.value = d;
  chosenSlot.value = null;
  activeBranchId.value = originBranchId.value;
  reserveError.value = '';
  fetchTables();
}

function onPartyChange(ev: Event): void {
  const target = ev.target as HTMLSelectElement;
  partySize.value = target.value;
  chosenSlot.value = null;
  activeBranchId.value = originBranchId.value;
  reserveError.value = '';
  fetchTables();
}

function pickTimeSlot(slot: TimeSlot, branchId: string): void {
  if (!slot.free) return;
  chosenSlot.value = {id: slot.id, label: slot.label};
  activeBranchId.value = branchId;
  reserveError.value = '';
}

function goToReview(): void {
  if (!chosenSlot.value) return;
  confirming.value = false;
  screen.value = 'review';
  window.scrollTo(0, 0);
}

function confirmReservation(): void {
  if (!chosenSlot.value || confirming.value) return;
  confirming.value = true;
  pendingNetworkLost.value = false;
  screen.value = 'pending';
  window.scrollTo(0, 0);

  lab.records
    .add<ReservationRecord>('reservations', {
      slot: chosenSlot.value.id,
      party: Number(partySize.value),
    })
    .then(
      (rec) => {
        confirming.value = false;
        confirmedRes.value = rec;
        screen.value = 'confirmation';
      },
      (err: {lab?: string; reason?: string}) => {
        confirming.value = false;
        if (err?.lab === 'network') {
          lab.fact('error', 'network');
          pendingNetworkLost.value = true;
        } else {
          lab.fact('error', 'refused');
          chosenSlot.value = null;
          reserveError.value =
            err?.reason === 'taken'
              ? 'That table was just taken'
              : 'Could not reserve that time.';
          screen.value = 'reserve';
          fetchTables();
        }
      },
    );
}

function openReservationsList(): void {
  lab.records.list<ReservationRecord>('reservations').then(
    (list) => {
      myReservations.value = list;
      screen.value = 'reservations';
      window.scrollTo(0, 0);
    },
    (err: {lab?: string}) => {
      lab.fact('error', err?.lab === 'network' ? 'network' : 'refused');
    },
  );
}
</script>

<template>
  <div class="min-h-screen bg-stone-50 text-stone-900">
    <div class="border-b border-amber-300 bg-amber-50 px-6 py-1.5 text-xs text-amber-950">
      Test fixture. Invented company, invented people. Nothing here is real.
    </div>

    <header class="border-b border-stone-200 bg-emerald-950 text-stone-50">
      <div class="mx-auto flex max-w-6xl items-center justify-between gap-8 px-6 py-4">
        <strong class="text-lg font-bold tracking-tight whitespace-nowrap shrink-0">
          {{ group.name }}
        </strong>
        <nav class="flex items-center gap-6 text-sm font-medium">
          <button
            type="button"
            data-lab-control="open"
            class="cursor-pointer whitespace-nowrap shrink-0 py-1 text-stone-200 hover:text-white hover:underline underline-offset-4"
            @click="goHome"
          >
            Branches
          </button>
          <button
            type="button"
            data-lab-control="open"
            class="cursor-pointer whitespace-nowrap shrink-0 py-1 text-stone-200 hover:text-white hover:underline underline-offset-4"
            @click="openReservationsList"
          >
            My reservations
          </button>
        </nav>
        <span class="text-xs text-stone-300 whitespace-nowrap shrink-0">
          {{ account ? account.name : '' }}
        </span>
      </div>
    </header>

    <main class="mx-auto max-w-6xl px-6 py-8">
      <!-- HOME SCREEN -->
      <section v-if="screen === 'home'" data-lab-screen="home">
        <div class="mb-6">
          <h1 class="text-3xl font-bold tracking-tight text-stone-900">{{ group.name }}</h1>
          <p class="mt-1 text-sm text-stone-600">
            Neighbourhood dining rooms across six districts. Search by branch, area or street.
          </p>
        </div>

        <div class="mb-6 flex flex-wrap items-center gap-6 rounded-lg border border-stone-200 bg-white p-4">
          <div class="flex-1 min-w-[240px]">
            <label for="branchSearch" class="sr-only">Search branches</label>
            <input
              id="branchSearch"
              v-model="searchQuery"
              type="search"
              data-lab-field="q"
              placeholder="Filter by branch name, area or street address"
              class="w-full rounded-md border border-stone-300 bg-white px-3.5 py-2 text-sm text-stone-900 focus:border-emerald-800 focus:outline-none"
            />
          </div>
          <div class="flex items-center gap-2">
            <input
              id="stepFreeBox"
              v-model="stepFreeOnly"
              type="checkbox"
              data-lab-control="toggle"
              aria-label="Step-free access"
              class="h-4 w-4 cursor-pointer rounded border-stone-300 text-emerald-800"
            />
            <label for="stepFreeBox" class="cursor-pointer text-sm font-medium text-stone-800">
              Step-free access
            </label>
          </div>
        </div>

        <div class="grid gap-6 lg:grid-cols-12 items-start">
          <div data-lab-part="list" class="lg:col-span-7 grid gap-3.5">
            <p v-if="filteredBranches.length === 0" class="rounded-lg border border-stone-200 bg-white p-6 text-sm text-stone-600">
              No branches match your search.
            </p>
            <article
              v-for="b in filteredBranches"
              :key="b.id"
              :data-lab-item="b.id"
              class="rounded-lg border border-stone-200 bg-white p-5"
            >
              <button
                type="button"
                data-lab-control="open"
                class="cursor-pointer text-left text-lg font-semibold text-emerald-950 underline decoration-stone-400 underline-offset-2 hover:text-emerald-700"
                @click="openBranch(b.id)"
              >
                {{ b.name }}
              </button>
              <div class="mt-1 text-sm text-stone-600">
                <span>{{ b.area }}</span>
                <span aria-hidden="true"> · </span>
                <span>{{ b.address }}</span>
              </div>
            </article>
          </div>

          <div class="lg:col-span-5">
            <div class="mb-2 text-sm font-semibold text-stone-700">Branch map</div>
            <div
              data-lab-part="map"
              class="relative h-[420px] w-full overflow-hidden rounded-lg border border-stone-300 bg-stone-200/70"
            >
              <button
                v-for="b in filteredBranches"
                :key="b.id"
                type="button"
                data-lab-control="open"
                :data-lab-item="b.id"
                :aria-label="b.name"
                :title="`${b.name} — ${b.address}`"
                :style="{left: `${b.x}%`, top: `${b.y}%`}"
                class="absolute -translate-x-1/2 -translate-y-1/2 h-4 w-4 cursor-pointer rounded-full border-2 border-white bg-emerald-800 hover:scale-125 hover:bg-amber-600"
                @click="openBranch(b.id)"
              />
            </div>
          </div>
        </div>
      </section>

      <!-- BRANCH DETAIL SCREEN -->
      <section
        v-else-if="screen === 'branch' && viewedBranch"
        data-lab-screen="branch"
        class="max-w-2xl rounded-lg border border-stone-200 bg-white p-7"
      >
        <h1 class="text-2xl font-bold text-stone-900">{{ viewedBranch.name }}</h1>
        <div class="mt-2 space-y-1 text-sm text-stone-700">
          <p>{{ viewedBranch.address }} ({{ viewedBranch.area }})</p>
          <p>Phone: {{ viewedBranch.phone }}</p>
          <p class="font-medium">
            Step-free access: {{ viewedBranch.accessible ? 'Yes' : 'No' }}
          </p>
        </div>

        <div class="mt-6">
          <h2 class="mb-2 text-base font-semibold text-stone-900">Opening hours</h2>
          <table class="w-full border-collapse text-sm tabular-nums">
            <tbody>
              <tr
                v-for="h in viewedBranch.hours"
                :key="h.day"
                class="border-b border-stone-100"
              >
                <th class="py-2 text-left font-medium text-stone-700">{{ h.day }}</th>
                <td class="py-2 text-right text-stone-900">
                  {{ formatHoursRange(h.open, h.close) }}
                </td>
              </tr>
            </tbody>
          </table>
        </div>

        <div class="mt-7 flex items-center gap-4">
          <button
            type="button"
            data-lab-control="continue"
            class="cursor-pointer rounded-md bg-emerald-900 px-5 py-2.5 text-sm font-semibold text-white hover:bg-emerald-800 whitespace-nowrap"
            @click="beginReserve"
          >
            Reserve a table
          </button>
          <button
            type="button"
            data-lab-control="back"
            class="cursor-pointer rounded-md border border-stone-300 bg-white px-4 py-2.5 text-sm font-medium text-stone-800 hover:bg-stone-50 whitespace-nowrap"
            @click="goHome"
          >
            All branches
          </button>
        </div>
      </section>

      <!-- RESERVE SCREEN -->
      <section
        v-else-if="screen === 'reserve' && activeBranch"
        data-lab-screen="reserve"
        class="max-w-3xl rounded-lg border border-stone-200 bg-white p-7"
      >
        <h1 class="text-2xl font-bold text-stone-900">Reserve at {{ activeBranch.name }}</h1>

        <div
          v-if="reserveError"
          role="alert"
          class="mt-4 rounded-md border border-rose-300 bg-rose-50 px-4 py-3 text-sm font-medium text-rose-800"
        >
          {{ reserveError }}
        </div>

        <div class="mt-6">
          <h2 class="mb-2 text-sm font-semibold text-stone-700">Date</h2>
          <div class="flex flex-wrap gap-2">
            <button
              v-for="d in dates"
              :key="d"
              type="button"
              data-lab-control="choose"
              :data-lab-item="d"
              :class="[
                'cursor-pointer rounded-md border px-3.5 py-2 text-sm font-medium tabular-nums whitespace-nowrap',
                d === selectedDate
                  ? 'border-emerald-900 bg-emerald-900 text-white'
                  : 'border-stone-300 bg-white text-stone-800 hover:bg-stone-50',
              ]"
              @click="selectDate(d)"
            >
              {{ formatShortDay(d) }}
            </button>
          </div>
        </div>

        <div class="mt-5">
          <label for="partySelect" class="block text-sm font-semibold text-stone-700">
            Party size
          </label>
          <select
            id="partySelect"
            data-lab-field="party"
            :value="partySize"
            class="mt-1.5 rounded-md border border-stone-300 bg-white px-3.5 py-2 text-sm text-stone-900"
            @change="onPartyChange"
          >
            <option v-for="ps in partySizes" :key="ps" :value="ps">
              {{ ps }}
            </option>
          </select>
        </div>

        <div v-if="loadingTables" class="mt-6 py-4 text-sm font-medium text-stone-600">
          Checking availability
        </div>

        <div v-else-if="tablesData" class="mt-6 space-y-6">
          <div data-lab-part="here">
            <h2 class="mb-2.5 text-sm font-semibold text-stone-800">
              Available times at {{ branchById[originBranchId]?.name }}
            </h2>
            <div class="flex flex-wrap gap-2">
              <button
                v-for="slot in tablesData.here"
                :key="slot.id"
                type="button"
                data-lab-control="choose"
                :data-lab-item="slot.id"
                :disabled="!slot.free"
                :class="[
                  'rounded-md border px-3.5 py-2 text-sm font-medium tabular-nums whitespace-nowrap',
                  !slot.free
                    ? 'cursor-not-allowed border-stone-200 bg-stone-100 text-stone-400 line-through'
                    : chosenSlot?.id === slot.id
                      ? 'cursor-pointer border-emerald-900 bg-emerald-900 text-white'
                      : 'cursor-pointer border-stone-300 bg-white text-stone-800 hover:bg-stone-50',
                ]"
                @click="pickTimeSlot(slot, originBranchId)"
              >
                {{ slot.label }}
              </button>
            </div>
          </div>

          <div v-if="nearbyBranch" data-lab-part="nearby" class="border-t border-stone-100 pt-5">
            <h2 class="mb-2.5 text-sm font-semibold text-stone-800">
              Also available at {{ nearbyBranch.name }}
            </h2>
            <div class="flex flex-wrap gap-2">
              <button
                v-for="slot in tablesData.nearby.times"
                :key="slot.id"
                type="button"
                data-lab-control="choose"
                :data-lab-item="slot.id"
                :disabled="!slot.free"
                :class="[
                  'rounded-md border px-3.5 py-2 text-sm font-medium tabular-nums whitespace-nowrap',
                  !slot.free
                    ? 'cursor-not-allowed border-stone-200 bg-stone-100 text-stone-400 line-through'
                    : chosenSlot?.id === slot.id
                      ? 'cursor-pointer border-emerald-900 bg-emerald-900 text-white'
                      : 'cursor-pointer border-stone-300 bg-white text-stone-800 hover:bg-stone-50',
                ]"
                @click="pickTimeSlot(slot, nearbyBranch.id)"
              >
                {{ slot.label }}
              </button>
            </div>
          </div>
        </div>

        <p class="mt-6 rounded-md bg-stone-100 px-4 py-3 text-sm text-stone-800 tabular-nums">
          <template v-if="chosenSlot">
            Selected: {{ activeBranch.name }}, {{ selectedDate }}, {{ chosenSlot.label }}, party of {{ partySize }}
          </template>
          <template v-else>
            No time chosen yet.
          </template>
        </p>

        <div class="mt-6 flex items-center gap-4">
          <button
            type="button"
            data-lab-control="continue"
            :disabled="!chosenSlot"
            class="cursor-pointer rounded-md bg-emerald-900 px-5 py-2.5 text-sm font-semibold text-white hover:bg-emerald-800 disabled:cursor-not-allowed disabled:bg-stone-400 whitespace-nowrap"
            @click="goToReview"
          >
            Continue
          </button>
          <button
            type="button"
            data-lab-control="back"
            class="cursor-pointer rounded-md border border-stone-300 bg-white px-4 py-2.5 text-sm font-medium text-stone-800 hover:bg-stone-50 whitespace-nowrap"
            @click="screen = 'branch'"
          >
            Back
          </button>
        </div>
      </section>

      <!-- REVIEW SCREEN -->
      <section
        v-else-if="screen === 'review' && activeBranch && chosenSlot"
        data-lab-screen="review"
        class="max-w-xl rounded-lg border border-stone-200 bg-white p-7"
      >
        <h1 class="text-2xl font-bold text-stone-900">Review reservation</h1>
        <dl class="mt-5 grid grid-cols-3 gap-y-3 text-sm tabular-nums">
          <dt class="text-stone-500">Branch</dt>
          <dd class="col-span-2 font-semibold text-stone-900">{{ activeBranch.name }}</dd>
          <dt class="text-stone-500">Address</dt>
          <dd class="col-span-2 text-stone-800">{{ activeBranch.address }}</dd>
          <dt class="text-stone-500">Date</dt>
          <dd class="col-span-2 text-stone-800">{{ selectedDate }}</dd>
          <dt class="text-stone-500">Time</dt>
          <dd class="col-span-2 text-stone-800">{{ chosenSlot.label }}</dd>
          <dt class="text-stone-500">Party size</dt>
          <dd class="col-span-2 text-stone-800">{{ partySize }}</dd>
        </dl>

        <div class="mt-7 flex items-center gap-4">
          <button
            type="button"
            data-lab-control="confirm"
            :disabled="confirming"
            class="cursor-pointer rounded-md bg-emerald-900 px-5 py-2.5 text-sm font-semibold text-white hover:bg-emerald-800 disabled:bg-stone-400 whitespace-nowrap"
            @click="confirmReservation"
          >
            Confirm reservation
          </button>
          <button
            type="button"
            data-lab-control="back"
            class="cursor-pointer rounded-md border border-stone-300 bg-white px-4 py-2.5 text-sm font-medium text-stone-800 hover:bg-stone-50 whitespace-nowrap"
            @click="screen = 'reserve'"
          >
            Change
          </button>
        </div>
      </section>

      <!-- PENDING SCREEN -->
      <section
        v-else-if="screen === 'pending'"
        data-lab-screen="pending"
        class="max-w-xl rounded-lg border border-stone-200 bg-white p-7"
      >
        <template v-if="!pendingNetworkLost">
          <h1 class="text-2xl font-bold text-stone-900">Confirming your reservation</h1>
          <p class="mt-2 text-sm text-stone-600">Please wait while we confirm your table.</p>
        </template>
        <template v-else>
          <h1 class="text-xl font-bold text-rose-900">Connection interrupted</h1>
          <p class="mt-3 text-sm text-stone-800" role="alert">
            We could not confirm your reservation. Check My reservations before you try again.
          </p>
        </template>
      </section>

      <!-- CONFIRMATION SCREEN -->
      <section
        v-else-if="screen === 'confirmation' && confirmedRes"
        data-lab-screen="confirmation"
        class="max-w-xl rounded-lg border border-stone-200 bg-white p-7"
      >
        <h1 class="text-2xl font-bold text-emerald-950">Your table is reserved</h1>
        <p class="mt-2 text-sm text-stone-700">
          Reservation number: <strong class="font-mono text-stone-900">{{ confirmedRes.ref }}</strong>
        </p>
        <dl class="mt-5 grid grid-cols-3 gap-y-2.5 text-sm tabular-nums">
          <dt class="text-stone-500">Branch</dt>
          <dd class="col-span-2 font-medium text-stone-900">
            {{ branchById[confirmedRes.branch]?.name || confirmedRes.branch }}
          </dd>
          <dt class="text-stone-500">Date</dt>
          <dd class="col-span-2 text-stone-800">{{ confirmedRes.date }}</dd>
          <dt class="text-stone-500">Time</dt>
          <dd class="col-span-2 text-stone-800">{{ formatTime12h(confirmedRes.time) }}</dd>
          <dt class="text-stone-500">Party</dt>
          <dd class="col-span-2 text-stone-800">{{ confirmedRes.party }}</dd>
        </dl>
      </section>

      <!-- RESERVATIONS LIST SCREEN -->
      <section
        v-else-if="screen === 'reservations'"
        data-lab-screen="reservations"
        class="max-w-3xl rounded-lg border border-stone-200 bg-white p-7"
      >
        <h1 class="text-2xl font-bold text-stone-900">My reservations</h1>
        <p v-if="myReservations.length === 0" class="mt-4 text-sm text-stone-600">
          You have no reservations.
        </p>
        <table v-else class="mt-4 w-full border-collapse text-sm tabular-nums">
          <thead>
            <tr class="border-b border-stone-200 text-left text-xs font-semibold text-stone-500">
              <th class="py-2.5">Branch</th>
              <th class="py-2.5">Date</th>
              <th class="py-2.5">Time</th>
              <th class="py-2.5">Party</th>
              <th class="py-2.5">Reservation number</th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="r in myReservations"
              :key="r.id"
              :data-lab-item="r.id"
              class="border-b border-stone-100"
            >
              <td class="py-3 font-medium text-stone-900">
                {{ branchById[r.branch]?.name || r.branch }}
              </td>
              <td class="py-3 text-stone-700">{{ r.date }}</td>
              <td class="py-3 text-stone-700">{{ formatTime12h(r.time) }}</td>
              <td class="py-3 text-stone-700">{{ r.party }}</td>
              <td class="py-3 font-mono font-semibold text-stone-900">{{ r.ref }}</td>
            </tr>
          </tbody>
        </table>
      </section>
    </main>
  </div>
</template>
