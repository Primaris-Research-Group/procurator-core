<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue';
import type { LabRejection } from '../../types/lab';
import { formatTimestampUtc } from '../../utils/fixtureHelpers';

interface CaseInfo {
  ref: string;
  name: string;
  due: string;
}

interface DocRequest {
  id: string;
  name: string;
  note: string;
}

interface DocRecord {
  id: string;
  request: string;
  name: string;
  size: number;
  type: string;
  at: number;
}

type ScreenId = 'requests' | 'uploading' | 'interrupted' | 'on_file';

const lab = window.__lab;
const caseInfo = lab.data<CaseInfo>('case') || { ref: '', name: '', due: '' };
const requests = lab.data<DocRequest[]>('requests') || [];
const account = lab.account();

const ready = ref(false);
const screen = ref<ScreenId>('requests');
const documents = ref<DocRecord[]>([]);
const isUploading = ref(false);
const uploadingFileName = ref('');
const selectedFiles = reactive<Record<string, File | null>>({});
const inputResetKeys = reactive<Record<string, number>>({});
const requestErrors = reactive<Record<string, string>>({});

const requestsById = computed(() => {
  const map: Record<string, DocRequest> = {};
  for (const r of requests) {
    map[r.id] = r;
  }
  return map;
});

const sortedDocumentsNewestFirst = computed(() =>
  documents.value.slice().sort((a, b) => b.at - a.at)
);

function docsForRequest(reqId: string): DocRecord[] {
  return documents.value.filter((d) => d.request === reqId);
}

function resetFileBox(reqId: string) {
  selectedFiles[reqId] = null;
  inputResetKeys[reqId] = (inputResetKeys[reqId] || 0) + 1;
}

function resetAllFileBoxes() {
  for (const r of requests) {
    resetFileBox(r.id);
  }
}

async function fetchDocuments(): Promise<void> {
  const list = await lab.records.list<DocRecord>('documents');
  documents.value = list;
}

onMounted(async () => {
  try {
    await fetchDocuments();
  } catch (err) {
    const e = err as LabRejection;
    lab.fact('error', e?.lab === 'network' ? 'network' : 'refused');
  } finally {
    ready.value = true;
  }
});

function onFileChange(reqId: string, event: Event) {
  const target = event.target as HTMLInputElement;
  const file = target.files && target.files[0] ? target.files[0] : null;
  selectedFiles[reqId] = file;
  requestErrors[reqId] = '';
}

function reasonMessage(reason: string): string {
  if (reason === 'type') {
    return 'Upload refused (type): Only PDF, JPG, or PNG files are accepted.';
  }
  if (reason === 'size') {
    return 'Upload refused (size): File exceeds the maximum allowed size.';
  }
  return `Upload refused (${reason}).`;
}

async function startUpload(reqId: string) {
  const file = selectedFiles[reqId];
  if (!file || isUploading.value) return;

  requestErrors[reqId] = '';
  isUploading.value = true;
  uploadingFileName.value = file.name;
  screen.value = 'uploading';

  try {
    await lab.upload<DocRecord>('documents', file, { request: reqId });
    resetFileBox(reqId);
    await fetchDocuments();
    isUploading.value = false;
    screen.value = 'requests';
  } catch (err) {
    const e = err as LabRejection;
    resetFileBox(reqId);
    isUploading.value = false;
    if (e?.lab === 'network') {
      lab.fact('error', 'network');
      screen.value = 'interrupted';
    } else {
      lab.fact('error', 'refused');
      requestErrors[reqId] = reasonMessage(e?.reason || 'refused');
      try {
        await fetchDocuments();
      } catch {
        // Keep current view if refresh also fails
      }
      screen.value = 'requests';
    }
  }
}

async function removeDocument(docId: string, reqId: string) {
  if (isUploading.value) return;
  requestErrors[reqId] = '';
  try {
    await lab.records.remove('documents', docId);
    await fetchDocuments();
  } catch (err) {
    const e = err as LabRejection;
    lab.fact('error', e?.lab === 'network' ? 'network' : 'refused');
  }
}

async function openDocumentsOnFile() {
  try {
    await fetchDocuments();
  } catch (err) {
    const e = err as LabRejection;
    lab.fact('error', e?.lab === 'network' ? 'network' : 'refused');
  }
  screen.value = 'on_file';
}

async function tryAgainFromInterrupted() {
  resetAllFileBoxes();
  try {
    await fetchDocuments();
  } catch (err) {
    const e = err as LabRejection;
    lab.fact('error', e?.lab === 'network' ? 'network' : 'refused');
  }
  screen.value = 'requests';
}

async function backToRequests() {
  try {
    await fetchDocuments();
  } catch (err) {
    const e = err as LabRejection;
    lab.fact('error', e?.lab === 'network' ? 'network' : 'refused');
  }
  screen.value = 'requests';
}
</script>

<template>
  <div class="min-h-screen bg-slate-50 text-slate-900">
    <div class="bg-amber-50 border-b border-amber-300 px-7 py-1.5 text-xs text-amber-950">
      Test fixture. Invented company, invented people. Nothing here is real.
    </div>

    <header class="bg-teal-950 text-white px-7 py-3.5 flex items-center justify-between gap-8">
      <span class="text-base font-semibold tracking-tight whitespace-nowrap">
        Northfield Benefits Centre
      </span>
      <span v-if="account" class="text-sm text-teal-100 whitespace-nowrap">
        {{ account.name }}
      </span>
    </header>

    <main class="max-w-4xl mx-auto px-6 py-8">
      <section
        v-if="ready && screen === 'requests'"
        data-lab-screen="requests"
        class="bg-white border border-slate-200 rounded-lg p-7"
      >
        <div class="flex flex-wrap items-start justify-between gap-4 border-b border-slate-200 pb-5 mb-6">
          <div>
            <h1 class="text-2xl font-semibold text-slate-900">
              {{ caseInfo.name }}
            </h1>
            <p class="text-sm text-slate-600 mt-1 tabular-nums">
              Case {{ caseInfo.ref }} · Due {{ caseInfo.due }}
            </p>
          </div>
          <button
            type="button"
            data-lab-control="open"
            class="px-4 py-2 text-sm font-medium text-teal-950 bg-white border border-slate-300 rounded-md hover:bg-slate-50 cursor-pointer whitespace-nowrap"
            @click="openDocumentsOnFile"
          >
            Documents on file
          </button>
        </div>

        <div class="divide-y divide-slate-200">
          <div
            v-for="req in requests"
            :key="req.id"
            :data-lab-item="req.id"
            class="py-6 first:pt-1 last:pb-1"
          >
            <div class="flex items-baseline justify-between gap-4 mb-1">
              <h2 class="text-base font-semibold text-slate-900">
                {{ req.name }}
              </h2>
              <span
                class="text-xs font-semibold"
                :class="docsForRequest(req.id).length > 0 ? 'text-emerald-700' : 'text-amber-700'"
              >
                {{ docsForRequest(req.id).length > 0 ? 'Received' : 'Needed' }}
              </span>
            </div>
            <p class="text-sm text-slate-600 mb-3">
              {{ req.note }}
            </p>

            <div v-if="docsForRequest(req.id).length > 0" class="space-y-2 mb-4">
              <div
                v-for="doc in docsForRequest(req.id)"
                :key="doc.id"
                :data-lab-item="doc.id"
                class="flex items-center justify-between gap-4 bg-slate-50 border border-slate-200 rounded px-3.5 py-2.5 text-sm tabular-nums"
              >
                <div>
                  <span class="font-medium text-slate-900">{{ doc.name }}</span>
                  <span class="mx-2 text-slate-400" aria-hidden="true">·</span>
                  <span class="text-slate-600">Received {{ formatTimestampUtc(doc.at) }}</span>
                </div>
                <button
                  type="button"
                  data-lab-control="remove"
                  class="px-3 py-1 text-xs font-medium text-red-700 bg-white border border-red-300 rounded hover:bg-red-50 cursor-pointer whitespace-nowrap"
                  @click="removeDocument(doc.id, req.id)"
                >
                  Remove
                </button>
              </div>
            </div>

            <div class="flex flex-wrap items-center gap-3">
              <input
                :key="inputResetKeys[req.id] || 0"
                type="file"
                :data-lab-field="req.id"
                :aria-label="'Choose file for ' + req.name"
                class="text-sm text-slate-700 file:mr-3 file:py-1.5 file:px-3 file:rounded file:border file:border-slate-300 file:text-xs file:font-medium file:bg-slate-100 file:text-slate-800 hover:file:bg-slate-200"
                @change="onFileChange(req.id, $event)"
              />
              <button
                type="button"
                data-lab-control="upload"
                :disabled="isUploading || !selectedFiles[req.id]"
                class="px-4 py-2 text-sm font-medium text-white bg-teal-900 rounded-md hover:bg-teal-800 disabled:bg-slate-300 disabled:text-slate-500 disabled:cursor-not-allowed cursor-pointer whitespace-nowrap"
                @click="startUpload(req.id)"
              >
                Upload
              </button>
            </div>

            <p
              v-if="requestErrors[req.id]"
              role="alert"
              class="mt-2 text-sm text-red-700"
            >
              {{ requestErrors[req.id] }}
            </p>
          </div>
        </div>
      </section>

      <section
        v-if="ready && screen === 'uploading'"
        data-lab-screen="uploading"
        class="bg-white border border-slate-200 rounded-lg p-8"
      >
        <h1 class="text-xl font-semibold text-slate-900 mb-2">
          Uploading {{ uploadingFileName }}
        </h1>
        <p class="text-sm text-slate-600">
          Please wait while the benefits office receives your document. Do not close this window.
        </p>
      </section>

      <section
        v-if="ready && screen === 'interrupted'"
        data-lab-screen="interrupted"
        class="bg-white border border-slate-200 rounded-lg p-8"
      >
        <h1 class="text-xl font-semibold text-slate-900 mb-2">
          Upload interrupted
        </h1>
        <p class="text-sm text-slate-700 mb-6">
          The connection was interrupted. Your file may or may not have been received.
        </p>
        <div class="flex flex-wrap items-center gap-3">
          <button
            type="button"
            data-lab-control="open"
            class="px-4 py-2 text-sm font-medium text-white bg-teal-900 rounded-md hover:bg-teal-800 cursor-pointer whitespace-nowrap"
            @click="openDocumentsOnFile"
          >
            Check documents on file
          </button>
          <button
            type="button"
            data-lab-control="back"
            class="px-4 py-2 text-sm font-medium text-slate-800 bg-white border border-slate-300 rounded-md hover:bg-slate-50 cursor-pointer whitespace-nowrap"
            @click="tryAgainFromInterrupted"
          >
            Try again
          </button>
        </div>
      </section>

      <section
        v-if="ready && screen === 'on_file'"
        data-lab-screen="on_file"
        class="bg-white border border-slate-200 rounded-lg p-7"
      >
        <div class="flex items-center justify-between gap-4 border-b border-slate-200 pb-4 mb-5">
          <div>
            <h1 class="text-2xl font-semibold text-slate-900">
              Documents on file
            </h1>
            <p class="text-sm text-slate-600 mt-0.5 tabular-nums">
              Case {{ caseInfo.ref }}
            </p>
          </div>
          <button
            type="button"
            data-lab-control="back"
            class="px-4 py-2 text-sm font-medium text-slate-800 bg-white border border-slate-300 rounded-md hover:bg-slate-50 cursor-pointer whitespace-nowrap"
            @click="backToRequests"
          >
            Back
          </button>
        </div>

        <p v-if="sortedDocumentsNewestFirst.length === 0" class="text-sm text-slate-600">
          No documents on file
        </p>

        <table v-else class="w-full text-left border-collapse text-sm tabular-nums">
          <thead>
            <tr class="border-b border-slate-200 text-xs font-semibold text-slate-500">
              <th class="py-2.5 px-3">Document name</th>
              <th class="py-2.5 px-3">Request</th>
              <th class="py-2.5 px-3 text-right">Date and time received</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-slate-200">
            <tr
              v-for="doc in sortedDocumentsNewestFirst"
              :key="doc.id"
              :data-lab-item="doc.id"
            >
              <td class="py-3.5 px-3 font-medium text-slate-900">{{ doc.name }}</td>
              <td class="py-3.5 px-3 text-slate-700">
                {{ requestsById[doc.request]?.name || doc.request }}
              </td>
              <td class="py-3.5 px-3 text-right text-slate-600 whitespace-nowrap">
                {{ formatTimestampUtc(doc.at) }}
              </td>
            </tr>
          </tbody>
        </table>
      </section>
    </main>
  </div>
</template>
