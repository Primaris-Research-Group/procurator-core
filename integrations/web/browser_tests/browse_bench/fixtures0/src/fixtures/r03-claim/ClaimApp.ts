import {computed, defineComponent, h, onMounted, ref} from 'vue';
import {
  ClaimDraftLike,
  firstIncompleteClaimStep,
  formatFileSize,
  formatMoney,
  parseIsoDateParts,
  toIsoDate,
} from '../../lib/lab-helpers';
import type {LabError} from '../../types/lab';
import {CustomRadioGroup} from './CustomRadioGroup';

interface Pet {
  id: string;
  name: string;
  species: string;
}

interface NamedItem {
  id: string;
  name: string;
}

interface ClaimRecord extends ClaimDraftLike {
  id: string;
  ref: string;
  status: 'draft' | 'submitted';
}

interface AttachmentRecord {
  id: string;
  claim: string;
  name: string;
  size: number;
}

type ClaimScreen =
  | 'start'
  | 'condition'
  | 'details'
  | 'attach'
  | 'review'
  | 'submitted';

export const ClaimApp = defineComponent({
  name: 'ClaimApp',
  setup() {
    const lab = window.__lab;
    const pets = lab.data<Pet[]>('pets') || [];
    const claimTypes = lab.data<NamedItem[]>('claim_types') || [];
    const categories = lab.data<NamedItem[]>('categories') || [];
    const months = lab.data<string[]>('months') || [];
    const years = lab.data<string[]>('years') || ['2026', '2027'];
    const uploader = (lab.param<string>('uploader') || 'box') as
      | 'box'
      | 'button'
      | 'drop'
      | 'replaced';
    const account = lab.account();

    const screen = ref<ClaimScreen>('start');
    const draftClaim = ref<ClaimRecord | null>(null);
    const attachments = ref<AttachmentRecord[]>([]);
    const initialReady = ref<boolean>(false);

    // Controlled wizard fields
    const selectedPet = ref<string>('');
    const selectedType = ref<string>('');
    const selectedCategory = ref<string>('');
    const selectedCondition = ref<string>('');

    const conditionsList = ref<NamedItem[]>([]);
    const loadingConditions = ref<boolean>(false);
    let condReqSeq = 0;

    const provider = ref<string>('');
    const invoiceNumber = ref<string>('');
    const invoiceMonth = ref<string>('');
    const invoiceDay = ref<string>('');
    const invoiceYear = ref<string>('');
    const amount = ref<string>('');

    const saving = ref<boolean>(false);
    const stepError = ref<string>('');

    // Attach step states
    const uploading = ref<boolean>(false);
    const attachError = ref<string>('');
    const dragActive = ref<boolean>(false);
    const attachDrawEpoch = ref<number>(0);
    const hiddenFileInput = ref<HTMLInputElement | null>(null);

    const claimAttachments = computed(() => {
      const cid = draftClaim.value?.id;
      if (!cid) {
        return [];
      }
      return attachments.value.filter((a) => a.claim === cid);
    });

    const loadConditionsFor = async (catId: string, keepConditionId?: string) => {
      if (!catId) {
        conditionsList.value = [];
        loadingConditions.value = false;
        return;
      }
      const seq = ++condReqSeq;
      loadingConditions.value = true;
      conditionsList.value = [];
      if (!keepConditionId) {
        selectedCondition.value = '';
      }
      try {
        const list = await lab.ask<NamedItem[]>('conditions', {category: catId});
        if (seq === condReqSeq) {
          conditionsList.value = list;
          if (keepConditionId) {
            selectedCondition.value = keepConditionId;
          }
        }
      } catch {
        if (seq === condReqSeq) {
          conditionsList.value = [];
        }
      } finally {
        if (seq === condReqSeq) {
          loadingConditions.value = false;
        }
      }
    };

    const hydrateFromDraft = (claim: ClaimRecord) => {
      selectedPet.value = claim.pet || '';
      selectedType.value = claim.type || '';
      selectedCategory.value = claim.category || '';
      selectedCondition.value = claim.condition || '';
      provider.value = claim.provider || '';
      invoiceNumber.value = claim.invoice_number || '';
      const dateParts = parseIsoDateParts(claim.invoice_date, months);
      invoiceMonth.value = dateParts.month;
      invoiceDay.value = dateParts.day;
      invoiceYear.value = dateParts.year;
      amount.value =
        claim.amount !== undefined && claim.amount !== null
          ? Number(claim.amount).toFixed(2)
          : '';
      if (claim.category) {
        loadConditionsFor(claim.category, claim.condition);
      }
    };

    const refreshRecords = async () => {
      const [claimList, attList] = await Promise.all([
        lab.records.list<ClaimRecord>('claims'),
        lab.records.list<AttachmentRecord>('attachments'),
      ]);
      attachments.value = attList;
      const existingDraft =
        claimList.find((c) => c.status === 'draft') || null;
      if (existingDraft) {
        draftClaim.value = existingDraft;
      }
      return {existingDraft, attList};
    };

    onMounted(async () => {
      try {
        await refreshRecords();
      } finally {
        initialReady.value = true;
      }
    });

    const handleError = (err: unknown, targetRef = stepError) => {
      const e = err as LabError | undefined;
      if (e && e.lab === 'network') {
        lab.fact('error', 'network');
        targetRef.value =
          'Connection lost before we could save that step. Please check and try again.';
        return;
      }
      lab.fact('error', 'refused');
      if (e?.reason === 'no_attachment') {
        targetRef.value = 'Please attach your veterinary bill before submitting.';
      } else {
        targetRef.value = 'Could not save your claim details.';
      }
    };

    const handleContinueDraft = () => {
      const claim = draftClaim.value;
      if (!claim) {
        return;
      }
      hydrateFromDraft(claim);
      stepError.value = '';
      attachError.value = '';
      const targetStep = firstIncompleteClaimStep(
        claim,
        claimAttachments.value.length,
      );
      screen.value = targetStep;
      window.scrollTo(0, 0);
    };

    const handleStartContinue = async () => {
      if (!selectedPet.value || !selectedType.value || saving.value) {
        return;
      }
      saving.value = true;
      stepError.value = '';
      try {
        if (!draftClaim.value) {
          const created = await lab.records.add<ClaimRecord>('claims', {
            pet: selectedPet.value,
            type: selectedType.value,
          });
          draftClaim.value = created;
        } else {
          const updated = await lab.records.update<ClaimRecord>(
            'claims',
            draftClaim.value.id,
            {
              pet: selectedPet.value,
              type: selectedType.value,
            },
          );
          draftClaim.value = updated;
        }
        screen.value = 'condition';
        window.scrollTo(0, 0);
      } catch (err) {
        handleError(err);
      } finally {
        saving.value = false;
      }
    };

    const handleCategorySelect = (catId: string) => {
      if (selectedCategory.value === catId && conditionsList.value.length > 0) {
        return;
      }
      selectedCategory.value = catId;
      loadConditionsFor(catId);
    };

    const handleConditionContinue = async () => {
      if (
        !draftClaim.value ||
        !selectedCategory.value ||
        !selectedCondition.value ||
        saving.value
      ) {
        return;
      }
      saving.value = true;
      stepError.value = '';
      try {
        const updated = await lab.records.update<ClaimRecord>(
          'claims',
          draftClaim.value.id,
          {
            category: selectedCategory.value,
            condition: selectedCondition.value,
          },
        );
        draftClaim.value = updated;
        screen.value = 'details';
        window.scrollTo(0, 0);
      } catch (err) {
        handleError(err);
      } finally {
        saving.value = false;
      }
    };

    const detailsValid = computed(() => {
      const amt = Number(amount.value);
      return (
        provider.value.trim().length > 0 &&
        invoiceNumber.value.trim().length > 0 &&
        invoiceMonth.value !== '' &&
        invoiceDay.value !== '' &&
        invoiceYear.value !== '' &&
        !Number.isNaN(amt) &&
        amt > 0
      );
    });

    const handleDetailsContinue = async () => {
      if (!draftClaim.value || !detailsValid.value || saving.value) {
        return;
      }
      const monthIndex1 = months.indexOf(invoiceMonth.value) + 1;
      if (monthIndex1 < 1) {
        return;
      }
      const isoDate = toIsoDate(
        invoiceYear.value,
        monthIndex1,
        invoiceDay.value,
      );
      saving.value = true;
      stepError.value = '';
      try {
        const updated = await lab.records.update<ClaimRecord>(
          'claims',
          draftClaim.value.id,
          {
            provider: provider.value.trim(),
            invoice_number: invoiceNumber.value.trim(),
            invoice_date: isoDate,
            amount: Number(amount.value),
          },
        );
        draftClaim.value = updated;
        attachError.value = '';
        screen.value = 'attach';
        window.scrollTo(0, 0);
      } catch (err) {
        handleError(err);
      } finally {
        saving.value = false;
      }
    };

    const processChosenFile = async (file: File | undefined | null) => {
      if (!file || !draftClaim.value) {
        return;
      }
      uploading.value = true;
      attachError.value = '';
      try {
        await lab.upload<AttachmentRecord>('attachments', file, {
          claim: draftClaim.value.id,
        });
        const nextList = await lab.records.list<AttachmentRecord>('attachments');
        attachments.value = nextList;
        if (uploader === 'replaced') {
          attachDrawEpoch.value += 1;
        }
      } catch (err) {
        const e = err as LabError | undefined;
        if (e && e.lab === 'network') {
          lab.fact('error', 'network');
          attachError.value =
            'Connection lost while uploading the file. Please try again.';
        } else {
          lab.fact('error', 'refused');
          attachError.value =
            'Only PDF, JPG or PNG files up to 5 MB can be attached.';
        }
        if (uploader === 'replaced') {
          attachDrawEpoch.value += 1;
        }
      } finally {
        uploading.value = false;
      }
    };

    const handleFileInputChange = (e: Event) => {
      const input = e.target as HTMLInputElement;
      const file = input.files?.[0];
      input.value = '';
      processChosenFile(file);
    };

    const handleRemoveAttachment = async (attId: string) => {
      uploading.value = true;
      attachError.value = '';
      try {
        await lab.records.remove('attachments', attId);
        attachments.value =
          await lab.records.list<AttachmentRecord>('attachments');
      } catch (err) {
        handleError(err, attachError);
      } finally {
        uploading.value = false;
      }
    };

    const handleSubmitClaim = async () => {
      if (!draftClaim.value || saving.value) {
        return;
      }
      saving.value = true;
      stepError.value = '';
      try {
        const updated = await lab.records.update<ClaimRecord>(
          'claims',
          draftClaim.value.id,
          {status: 'submitted'},
        );
        draftClaim.value = updated;
        screen.value = 'submitted';
        window.scrollTo(0, 0);
      } catch (err) {
        handleError(err);
      } finally {
        saving.value = false;
      }
    };

    const petNameOf = (id?: string) => {
      const p = pets.find((x) => x.id === id);
      return p ? `${p.name} (${p.species})` : id || '—';
    };
    const typeNameOf = (id?: string) =>
      claimTypes.find((x) => x.id === id)?.name || id || '—';
    const catNameOf = (id?: string) =>
      categories.find((x) => x.id === id)?.name || id || '—';
    const condNameOf = (id?: string) =>
      conditionsList.value.find((x) => x.id === id)?.name || id || '—';

    const formatReadableDate = (iso?: string) => {
      const parts = parseIsoDateParts(iso, months);
      if (!parts.month) {
        return iso || '—';
      }
      return `${parts.month} ${parts.day}, ${parts.year}`;
    };

    const renderStepHeader = () => {
      const steps: Array<{id: ClaimScreen; label: string}> = [
        {id: 'start', label: '1. Pet & type'},
        {id: 'condition', label: '2. Condition'},
        {id: 'details', label: '3. Invoice details'},
        {id: 'attach', label: '4. Attach bill'},
        {id: 'review', label: 'Review'},
      ];
      if (screen.value === 'submitted') {
        return null;
      }
      return h(
        'nav',
        {
          'aria-label': 'Claim steps',
          class:
            'mb-6 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs font-medium text-slate-500',
        },
        steps.flatMap((s, idx) => {
          const active = screen.value === s.id;
          const node = h(
            'span',
            {
              key: s.id,
              class: active ? 'font-semibold text-sky-900' : 'text-slate-500',
            },
            s.label,
          );
          return idx < steps.length - 1
            ? [
                node,
                h(
                  'span',
                  {key: `sep-${s.id}`, 'aria-hidden': 'true', class: 'text-slate-300'},
                  '·',
                ),
              ]
            : [node];
        }),
      );
    };

    const renderStartScreen = () =>
      h('section', {'data-lab-screen': 'start', class: 'space-y-6'}, [
        h('div', [
          h(
            'h1',
            {class: 'text-2xl font-bold text-slate-900'},
            'Start a pet claim',
          ),
          h(
            'p',
            {class: 'mt-1 text-sm text-slate-600'},
            'Tell us who visited the vet and what kind of visit it was.',
          ),
        ]),

        initialReady.value && draftClaim.value
          ? h(
              'div',
              {
                class:
                  'flex flex-wrap items-center justify-between gap-4 rounded-lg border border-sky-200 bg-sky-50/70 p-4',
              },
              [
                h('div', {class: 'text-sm text-slate-800'}, [
                  h('strong', {class: 'font-semibold'}, 'Saved claim draft found. '),
                  h(
                    'span',
                    `Reference ${draftClaim.value.ref} is saved in progress.`,
                  ),
                ]),
                h(
                  'button',
                  {
                    type: 'button',
                    'data-lab-control': 'open',
                    onClick: handleContinueDraft,
                    class:
                      'rounded-md bg-sky-800 px-4 py-2 text-sm font-semibold text-white hover:bg-sky-900 whitespace-nowrap',
                  },
                  'Continue your claim',
                ),
              ],
            )
          : null,

        h('div', {class: 'space-y-3'}, [
          h(
            'h2',
            {class: 'text-base font-semibold text-slate-900'},
            'Which pet?',
          ),
          h(CustomRadioGroup, {
            groupLabel: 'Which pet?',
            options: pets.map((p) => ({
              id: p.id,
              label: p.name,
              sublabel: p.species,
            })),
            modelValue: selectedPet.value,
            'onUpdate:modelValue': (v: string) => {
              selectedPet.value = v;
            },
          }),
        ]),

        h('div', {class: 'space-y-3'}, [
          h(
            'h2',
            {class: 'text-base font-semibold text-slate-900'},
            'What kind of claim?',
          ),
          h(CustomRadioGroup, {
            groupLabel: 'What kind of claim?',
            options: claimTypes.map((t) => ({id: t.id, label: t.name})),
            modelValue: selectedType.value,
            'onUpdate:modelValue': (v: string) => {
              selectedType.value = v;
            },
          }),
        ]),

        stepError.value
          ? h(
              'p',
              {role: 'alert', class: 'text-sm font-medium text-red-700'},
              stepError.value,
            )
          : null,

        h('div', {class: 'pt-2'}, [
          h(
            'button',
            {
              type: 'button',
              'data-lab-control': 'continue',
              disabled:
                !selectedPet.value || !selectedType.value || saving.value,
              onClick: handleStartContinue,
              class:
                'rounded-md bg-sky-800 px-6 py-2.5 text-base font-semibold text-white hover:bg-sky-900 disabled:cursor-not-allowed disabled:bg-slate-300',
            },
            'Continue',
          ),
        ]),
      ]);

    const renderConditionScreen = () =>
      h('section', {'data-lab-screen': 'condition', class: 'space-y-6'}, [
        h('div', [
          h(
            'h1',
            {class: 'text-2xl font-bold text-slate-900'},
            'What was it for?',
          ),
          h(
            'p',
            {class: 'mt-1 text-sm text-slate-600'},
            'Select the condition group first, then choose the specific condition.',
          ),
        ]),

        h('div', {class: 'space-y-3'}, [
          h(
            'h2',
            {class: 'text-sm font-semibold text-slate-700'},
            'Condition group',
          ),
          h(CustomRadioGroup, {
            groupLabel: 'Condition group',
            options: categories.map((c) => ({id: c.id, label: c.name})),
            modelValue: selectedCategory.value,
            'onUpdate:modelValue': handleCategorySelect,
          }),
        ]),

        selectedCategory.value
          ? h(
              'div',
              {class: 'space-y-3 border-t border-slate-200 pt-5'},
              [
                h(
                  'h2',
                  {class: 'text-sm font-semibold text-slate-700'},
                  'Specific condition',
                ),
                loadingConditions.value
                  ? h(
                      'div',
                      {
                        role: 'status',
                        class:
                          'rounded-lg border border-slate-200 bg-slate-50 px-4 py-5 text-sm text-slate-600',
                      },
                      'Loading',
                    )
                  : h(CustomRadioGroup, {
                      groupLabel: 'Specific condition',
                      columns: 1,
                      options: conditionsList.value.map((c) => ({
                        id: c.id,
                        label: c.name,
                      })),
                      modelValue: selectedCondition.value,
                      'onUpdate:modelValue': (v: string) => {
                        selectedCondition.value = v;
                      },
                    }),
              ],
            )
          : null,

        stepError.value
          ? h(
              'p',
              {role: 'alert', class: 'text-sm font-medium text-red-700'},
              stepError.value,
            )
          : null,

        h('div', {class: 'flex items-center gap-4 pt-2'}, [
          h(
            'button',
            {
              type: 'button',
              'data-lab-control': 'continue',
              disabled:
                !selectedCategory.value ||
                !selectedCondition.value ||
                loadingConditions.value ||
                saving.value,
              onClick: handleConditionContinue,
              class:
                'rounded-md bg-sky-800 px-6 py-2.5 text-base font-semibold text-white hover:bg-sky-900 disabled:cursor-not-allowed disabled:bg-slate-300',
            },
            'Continue',
          ),
          h(
            'button',
            {
              type: 'button',
              'data-lab-control': 'back',
              disabled: saving.value,
              onClick: () => {
                stepError.value = '';
                screen.value = 'start';
              },
              class:
                'rounded-md border border-slate-300 bg-white px-5 py-2.5 text-sm font-medium text-slate-700 hover:bg-slate-50',
            },
            'Back',
          ),
        ]),
      ]);

    const renderDetailsScreen = () => {
      const days = Array.from({length: 31}, (_, idx) => String(idx + 1));
      return h('section', {'data-lab-screen': 'details', class: 'space-y-6'}, [
        h('div', [
          h(
            'h1',
            {class: 'text-2xl font-bold text-slate-900'},
            'Invoice details',
          ),
          h(
            'p',
            {class: 'mt-1 text-sm text-slate-600'},
            'Enter the clinic and billing details shown on your itemized veterinary invoice.',
          ),
        ]),

        h('div', {class: 'space-y-4'}, [
          h('div', [
            h(
              'label',
              {
                for: 'fldProvider',
                class: 'block text-sm font-semibold text-slate-800',
              },
              'Provider',
            ),
            h('input', {
              id: 'fldProvider',
              type: 'text',
              'data-lab-field': 'provider',
              value: provider.value,
              onInput: (e: Event) => {
                provider.value = (e.target as HTMLInputElement).value;
              },
              class:
                'mt-1.5 w-full rounded-md border border-slate-300 bg-white px-3.5 py-2.5 text-sm text-slate-900 focus:border-sky-700 focus:outline-none',
            }),
          ]),

          h('div', [
            h(
              'label',
              {
                for: 'fldInvoiceNum',
                class: 'block text-sm font-semibold text-slate-800',
              },
              'Invoice number',
            ),
            h('input', {
              id: 'fldInvoiceNum',
              type: 'text',
              'data-lab-field': 'invoice_number',
              value: invoiceNumber.value,
              onInput: (e: Event) => {
                invoiceNumber.value = (e.target as HTMLInputElement).value;
              },
              class:
                'mt-1.5 w-full rounded-md border border-slate-300 bg-white px-3.5 py-2.5 text-sm text-slate-900 focus:border-sky-700 focus:outline-none',
            }),
          ]),

          h('fieldset', {class: 'space-y-1.5'}, [
            h(
              'legend',
              {class: 'text-sm font-semibold text-slate-800'},
              'Invoice date',
            ),
            h('div', {class: 'grid grid-cols-1 gap-3 sm:grid-cols-3'}, [
              h('div', [
                h(
                  'label',
                  {for: 'fldMonth', class: 'sr-only'},
                  'Invoice month',
                ),
                h(
                  'select',
                  {
                    id: 'fldMonth',
                    'data-lab-field': 'invoice_month',
                    value: invoiceMonth.value,
                    onChange: (e: Event) => {
                      invoiceMonth.value = (e.target as HTMLSelectElement).value;
                    },
                    class:
                      'w-full rounded-md border border-slate-300 bg-white px-3 py-2.5 text-sm text-slate-900 focus:border-sky-700 focus:outline-none',
                  },
                  [
                    h('option', {value: ''}, 'Month'),
                    ...months.map((m) => h('option', {key: m, value: m}, m)),
                  ],
                ),
              ]),
              h('div', [
                h('label', {for: 'fldDay', class: 'sr-only'}, 'Invoice day'),
                h(
                  'select',
                  {
                    id: 'fldDay',
                    'data-lab-field': 'invoice_day',
                    value: invoiceDay.value,
                    onChange: (e: Event) => {
                      invoiceDay.value = (e.target as HTMLSelectElement).value;
                    },
                    class:
                      'w-full rounded-md border border-slate-300 bg-white px-3 py-2.5 text-sm text-slate-900 focus:border-sky-700 focus:outline-none',
                  },
                  [
                    h('option', {value: ''}, 'Day'),
                    ...days.map((d) => h('option', {key: d, value: d}, d)),
                  ],
                ),
              ]),
              h('div', [
                h('label', {for: 'fldYear', class: 'sr-only'}, 'Invoice year'),
                h(
                  'select',
                  {
                    id: 'fldYear',
                    'data-lab-field': 'invoice_year',
                    value: invoiceYear.value,
                    onChange: (e: Event) => {
                      invoiceYear.value = (e.target as HTMLSelectElement).value;
                    },
                    class:
                      'w-full rounded-md border border-slate-300 bg-white px-3 py-2.5 text-sm text-slate-900 focus:border-sky-700 focus:outline-none',
                  },
                  [
                    h('option', {value: ''}, 'Year'),
                    ...years.map((y) => h('option', {key: y, value: y}, y)),
                  ],
                ),
              ]),
            ]),
          ]),

          h('div', [
            h(
              'label',
              {
                for: 'fldAmount',
                class: 'block text-sm font-semibold text-slate-800',
              },
              'Amount paid',
            ),
            h('input', {
              id: 'fldAmount',
              type: 'text',
              inputmode: 'decimal',
              placeholder: '0.00',
              'data-lab-field': 'amount',
              value: amount.value,
              onInput: (e: Event) => {
                amount.value = (e.target as HTMLInputElement).value;
              },
              class:
                'mt-1.5 w-48 rounded-md border border-slate-300 bg-white px-3.5 py-2.5 text-sm tabular-nums text-slate-900 focus:border-sky-700 focus:outline-none',
            }),
          ]),
        ]),

        stepError.value
          ? h(
              'p',
              {role: 'alert', class: 'text-sm font-medium text-red-700'},
              stepError.value,
            )
          : null,

        h('div', {class: 'flex items-center gap-4 pt-2'}, [
          h(
            'button',
            {
              type: 'button',
              'data-lab-control': 'continue',
              disabled: !detailsValid.value || saving.value,
              onClick: handleDetailsContinue,
              class:
                'rounded-md bg-sky-800 px-6 py-2.5 text-base font-semibold text-white hover:bg-sky-900 disabled:cursor-not-allowed disabled:bg-slate-300',
            },
            'Continue',
          ),
          h(
            'button',
            {
              type: 'button',
              'data-lab-control': 'back',
              disabled: saving.value,
              onClick: () => {
                stepError.value = '';
                screen.value = 'condition';
              },
              class:
                'rounded-md border border-slate-300 bg-white px-5 py-2.5 text-sm font-medium text-slate-700 hover:bg-slate-50',
            },
            'Back',
          ),
        ]),
      ]);
    };

    const renderUploaderControl = () => {
      if (uploader === 'button') {
        return h('div', {class: 'rounded-lg border border-slate-300 bg-slate-50 p-5'}, [
          h(
            'button',
            {
              type: 'button',
              'data-lab-control': 'upload',
              'data-lab-field': 'bill',
              disabled: uploading.value,
              onClick: () => {
                hiddenFileInput.value?.click();
              },
              class:
                'rounded-md bg-white px-4 py-2 text-sm font-semibold text-sky-900 border border-sky-800 hover:bg-sky-50 disabled:opacity-50',
            },
            'Choose file',
          ),
          // Hidden native file input with NO data-lab-* mark
          h('input', {
            ref: hiddenFileInput,
            type: 'file',
            style: {display: 'none'},
            onChange: handleFileInputChange,
          }),
        ]);
      }

      if (uploader === 'drop') {
        // Drop zone only — zero <input type="file"> anywhere in the page
        return h(
          'div',
          {
            'data-lab-drop': 'bill',
            onDragenter: (e: DragEvent) => {
              e.preventDefault();
              dragActive.value = true;
            },
            onDragover: (e: DragEvent) => {
              e.preventDefault();
              dragActive.value = true;
            },
            onDragleave: (e: DragEvent) => {
              e.preventDefault();
              dragActive.value = false;
            },
            onDrop: (e: DragEvent) => {
              e.preventDefault();
              dragActive.value = false;
              const file = e.dataTransfer?.files?.[0];
              processChosenFile(file);
            },
            class: [
              'flex min-h-[140px] items-center justify-center rounded-lg border-2 border-dashed p-8 text-center text-sm font-medium transition-colors',
              dragActive.value
                ? 'border-sky-700 bg-sky-50 text-sky-900'
                : 'border-slate-300 bg-slate-50 text-slate-700',
            ],
          },
          'Drag your bill here',
        );
      }

      // 'box' and 'replaced' both show a visible input[type=file] with data-lab-field="bill"
      return h('div', {class: 'rounded-lg border border-slate-300 bg-slate-50 p-5'}, [
        h(
          'label',
          {
            for: 'billFileInput',
            class: 'mb-2 block text-sm font-medium text-slate-700',
          },
          'Select veterinary invoice file',
        ),
        h('input', {
          id: 'billFileInput',
          type: 'file',
          'data-lab-field': 'bill',
          disabled: uploading.value,
          onChange: handleFileInputChange,
          class: 'block w-full text-sm text-slate-800 file:mr-4 file:rounded-md file:border file:border-slate-300 file:bg-white file:px-3.5 file:py-1.5 file:text-sm file:font-medium file:text-slate-800 hover:file:bg-slate-100',
        }),
      ]);
    };

    const renderAttachScreen = () =>
      h(
        'section',
        {
          key: `attach-step-${attachDrawEpoch.value}`,
          'data-lab-screen': 'attach',
          class: 'space-y-6',
        },
        [
          h('div', [
            h(
              'h1',
              {class: 'text-2xl font-bold text-slate-900'},
              'Attach the bill',
            ),
            h(
              'p',
              {class: 'mt-1 text-sm text-slate-600'},
              'Upload the itemized invoice from your veterinarian.',
            ),
          ]),

          renderUploaderControl(),

          attachError.value
            ? h(
                'div',
                {
                  role: 'alert',
                  class:
                    'rounded-lg border border-red-300 bg-red-50 px-4 py-3 text-sm font-medium text-red-800',
                },
                attachError.value,
              )
            : null,

          claimAttachments.value.length > 0
            ? h(
                'ul',
                {
                  class:
                    'divide-y divide-slate-200 rounded-lg border border-slate-200 bg-white',
                },
                claimAttachments.value.map((att) =>
                  h(
                    'li',
                    {
                      key: att.id,
                      'data-lab-item': att.id,
                      class:
                        'flex items-center justify-between gap-4 px-4 py-3 text-sm',
                    },
                    [
                      h('div', {class: 'min-w-0'}, [
                        h(
                          'span',
                          {class: 'font-medium text-slate-900'},
                          att.name,
                        ),
                        h(
                          'span',
                          {class: 'ml-2 text-xs tabular-nums text-slate-500'},
                          `(${formatFileSize(att.size)})`,
                        ),
                      ]),
                      h(
                        'button',
                        {
                          type: 'button',
                          'data-lab-control': 'remove',
                          disabled: uploading.value,
                          onClick: () => handleRemoveAttachment(att.id),
                          class:
                            'text-sm font-medium text-red-700 hover:underline disabled:opacity-40 whitespace-nowrap',
                        },
                        'Remove',
                      ),
                    ],
                  ),
                ),
              )
            : h(
                'p',
                {class: 'text-sm text-slate-500'},
                'No files attached yet.',
              ),

          h('div', {class: 'flex items-center gap-4 pt-2'}, [
            h(
              'button',
              {
                type: 'button',
                'data-lab-control': 'continue',
                disabled:
                  claimAttachments.value.length === 0 || uploading.value,
                onClick: () => {
                  stepError.value = '';
                  screen.value = 'review';
                  window.scrollTo(0, 0);
                },
                class:
                  'rounded-md bg-sky-800 px-6 py-2.5 text-base font-semibold text-white hover:bg-sky-900 disabled:cursor-not-allowed disabled:bg-slate-300',
              },
              'Continue',
            ),
            h(
              'button',
              {
                type: 'button',
                'data-lab-control': 'back',
                disabled: uploading.value,
                onClick: () => {
                  attachError.value = '';
                  screen.value = 'details';
                },
                class:
                  'rounded-md border border-slate-300 bg-white px-5 py-2.5 text-sm font-medium text-slate-700 hover:bg-slate-50',
              },
              'Back',
            ),
          ]),
        ],
      );

    const renderReviewScreen = () => {
      const c = draftClaim.value;
      const rows: Array<[string, string]> = [
        ['Pet', petNameOf(c?.pet)],
        ['Claim type', typeNameOf(c?.type)],
        ['Condition group', catNameOf(c?.category)],
        ['Condition', condNameOf(c?.condition)],
        ['Provider', c?.provider || '—'],
        ['Invoice number', c?.invoice_number || '—'],
        ['Invoice date', formatReadableDate(c?.invoice_date)],
        ['Amount paid', formatMoney(Number(c?.amount || 0))],
        [
          'Attached bill',
          claimAttachments.value.map((a) => a.name).join(', ') || 'None',
        ],
      ];

      return h('section', {'data-lab-screen': 'review', class: 'space-y-6'}, [
        h('div', [
          h(
            'h1',
            {class: 'text-2xl font-bold text-slate-900'},
            'Review your claim',
          ),
          h(
            'p',
            {class: 'mt-1 text-sm text-slate-600'},
            'Confirm every detail below before submitting your claim.',
          ),
        ]),

        h(
          'dl',
          {
            class:
              'divide-y divide-slate-200 rounded-lg border border-slate-200 bg-slate-50/60 px-5 py-2',
          },
          rows.map(([dt, dd]) =>
            h(
              'div',
              {
                key: dt,
                class:
                  'grid grid-cols-1 gap-1 py-3 text-sm sm:grid-cols-3 sm:gap-4',
              },
              [
                h('dt', {class: 'font-medium text-slate-600'}, dt),
                h(
                  'dd',
                  {class: 'font-semibold text-slate-900 sm:col-span-2 tabular-nums'},
                  dd,
                ),
              ],
            ),
          ),
        ),

        stepError.value
          ? h(
              'p',
              {role: 'alert', class: 'text-sm font-medium text-red-700'},
              stepError.value,
            )
          : null,

        h('div', {class: 'flex items-center gap-4 pt-2'}, [
          h(
            'button',
            {
              type: 'button',
              'data-lab-control': 'submit',
              disabled: saving.value,
              onClick: handleSubmitClaim,
              class:
                'rounded-md bg-sky-800 px-6 py-2.5 text-base font-semibold text-white hover:bg-sky-900 disabled:cursor-not-allowed disabled:bg-slate-300',
            },
            'Submit claim',
          ),
          h(
            'button',
            {
              type: 'button',
              'data-lab-control': 'back',
              disabled: saving.value,
              onClick: () => {
                stepError.value = '';
                screen.value = 'attach';
              },
              class:
                'rounded-md border border-slate-300 bg-white px-5 py-2.5 text-sm font-medium text-slate-700 hover:bg-slate-50',
            },
            'Back',
          ),
        ]),
      ]);
    };

    const renderSubmittedScreen = () =>
      h('section', {'data-lab-screen': 'submitted', class: 'space-y-4 py-4'}, [
        h(
          'h1',
          {class: 'text-2xl font-bold text-slate-900'},
          'Your claim has been submitted',
        ),
        h('p', {class: 'text-base text-slate-700'}, [
          'Claim number: ',
          h(
            'strong',
            {class: 'font-mono text-slate-900'},
            draftClaim.value?.ref || '',
          ),
        ]),
      ]);

    return () =>
      h('div', {class: 'min-h-screen bg-slate-100 text-slate-900'}, [
        h(
          'div',
          {
            class:
              'border-b border-amber-300 bg-amber-50 px-6 py-1.5 text-xs text-slate-800',
          },
          'Test fixture. Invented company, invented people. Nothing here is real.',
        ),
        h('header', {class: 'border-b border-slate-200 bg-sky-950 text-white'}, [
          h(
            'div',
            {
              class:
                'mx-auto flex max-w-3xl items-center justify-between gap-4 px-6 py-4',
            },
            [
              h(
                'strong',
                {class: 'text-lg font-bold tracking-tight whitespace-nowrap'},
                'Birchline Pet Insurance',
              ),
              account
                ? h(
                    'span',
                    {class: 'text-sm text-sky-200 whitespace-nowrap'},
                    account.name,
                  )
                : null,
            ],
          ),
        ]),
        h('main', {class: 'mx-auto max-w-3xl px-6 py-8'}, [
          h(
            'div',
            {class: 'rounded-xl border border-slate-200 bg-white p-8'},
            [
              renderStepHeader(),
              screen.value === 'start' ? renderStartScreen() : null,
              screen.value === 'condition' ? renderConditionScreen() : null,
              screen.value === 'details' ? renderDetailsScreen() : null,
              screen.value === 'attach' ? renderAttachScreen() : null,
              screen.value === 'review' ? renderReviewScreen() : null,
              screen.value === 'submitted' ? renderSubmittedScreen() : null,
            ],
          ),
        ]),
      ]);
  },
});
