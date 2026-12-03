import '../../src/shared/labTypes';
import {
  buildSaveErrorMessage,
  formatWholeDollars,
  orderedOptionLabels,
  sortBuildsNewestFirst,
} from '../../src/shared/formatters';

interface TrimItem {
  id: string;
  name: string;
  adds: number;
}

interface ModelItem {
  id: string;
  name: string;
  base: number;
  trims: TrimItem[];
}

interface RegionAnswer {
  id: string | null;
  name: string | null;
}

interface OptionItem {
  id: string;
  label: string;
  price: number;
  offered: boolean;
}

interface PriceBreakdown {
  base: number;
  options: number;
  destination: number;
  total: number;
  error?: string;
}

interface BuildRecord {
  id: string;
  ref: string;
  model: string;
  trim: string;
  options: string[];
  zip: string;
  region: string;
  total: number;
  at?: number;
}

interface EnrichedBuild extends BuildRecord {
  modelName: string;
  trimName: string;
  optionLabels: string[];
}

type ScreenId =
  | 'home'
  | 'configure'
  | 'zip'
  | 'pending'
  | 'saved'
  | 'unconfirmed'
  | 'builds';

type ZipDialogMode = 'before' | 'change' | 'after';

function escapeHtml(value: string): string {
  return String(value)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

const SHARED_SHADOW_CSS = `
  :host {
    display: block;
  }
  :host([hidden]) {
    display: none !important;
  }
  *, *::before, *::after {
    box-sizing: border-box;
  }
  .page-title {
    margin: 0 0 6px;
    font-size: 24px;
    font-weight: 600;
    color: #0f172a;
  }
  .page-sub {
    margin: 0 0 24px;
    color: #475569;
    font-size: 14px;
  }
  .btn {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    padding: 8px 16px;
    font: inherit;
    font-size: 14px;
    font-weight: 500;
    border-radius: 6px;
    border: 1px solid #cbd5e1;
    background: #ffffff;
    color: #1e293b;
    cursor: pointer;
    white-space: nowrap;
  }
  .btn:hover:not(:disabled) {
    background: #f1f5f9;
  }
  .btn:disabled {
    opacity: 0.55;
    cursor: not-allowed;
  }
  .btn-primary {
    background: #0f172a;
    border-color: #0f172a;
    color: #ffffff;
  }
  .btn-primary:hover:not(:disabled) {
    background: #1e293b;
  }
  .btn-danger {
    color: #991b1b;
    border-color: #fca5a5;
  }
  .btn-danger:hover:not(:disabled) {
    background: #fef2f2;
  }
  .panel {
    background: #ffffff;
    border: 1px solid #e2e8f0;
    border-radius: 10px;
    padding: 24px;
  }
  .error-text {
    color: #b91c1c;
    font-size: 14px;
    font-weight: 500;
  }
`;

// 1. Custom element: <vehicle-configurator> (open shadow root)
interface ConfiguratorProps {
  model: ModelItem;
  trim: TrimItem;
  zip: string;
  regionName: string;
  options: OptionItem[];
  selectedOptionIds: string[];
  price: PriceBreakdown | null;
  saving: boolean;
  saveError: string;
  onChangeZip: () => void;
  onChooseTrim: (trimId: string) => void;
  onToggleOption: (optId: string) => void;
  onSaveBuild: () => void;
}

class VehicleConfiguratorElement extends HTMLElement {
  private root: ShadowRoot;
  private props: ConfiguratorProps | null = null;

  constructor() {
    super();
    this.root = this.attachShadow({mode: 'open'});
  }

  setProps(next: ConfiguratorProps) {
    this.props = next;
    this.render();
  }

  updatePriceOnly(price: PriceBreakdown | null) {
    if (!this.props) return;
    this.props = {...this.props, price};
    const baseEl = this.root.getElementById('price-base');
    const optEl = this.root.getElementById('price-options');
    const destEl = this.root.getElementById('price-dest');
    const totalEl = this.root.getElementById('price-total');
    if (baseEl && optEl && destEl && totalEl && price && !price.error) {
      baseEl.textContent = formatWholeDollars(price.base);
      optEl.textContent = formatWholeDollars(price.options);
      destEl.textContent = formatWholeDollars(price.destination);
      totalEl.textContent = formatWholeDollars(price.total);
    }
  }

  updateSelectedTrim(trim: TrimItem) {
    if (!this.props) return;
    this.props = {...this.props, trim, saveError: ''};
    const trimBtns = this.root.querySelectorAll<HTMLButtonElement>('button[data-trim-id]');
    trimBtns.forEach((btn) => {
      const isSelected = btn.getAttribute('data-trim-id') === trim.id;
      btn.setAttribute('aria-checked', isSelected ? 'true' : 'false');
    });
  }

  clearContent() {
    this.root.innerHTML = '';
  }

  private render() {
    const p = this.props;
    if (!p) {
      this.root.innerHTML = '';
      return;
    }

    const selectedSet = new Set(p.selectedOptionIds);
    const price = p.price && !p.price.error ? p.price : null;

    this.root.innerHTML = `
      <style>
        ${SHARED_SHADOW_CSS}
        .config-grid {
          display: grid;
          grid-template-columns: 1fr 320px;
          gap: 24px;
          align-items: start;
        }
        @media (max-width: 840px) {
          .config-grid {
            grid-template-columns: 1fr;
          }
        }
        .zip-banner {
          display: flex;
          align-items: center;
          justify-content: space-between;
          gap: 16px;
          padding: 12px 16px;
          background: #f1f5f9;
          border: 1px solid #cbd5e1;
          border-radius: 8px;
          margin-bottom: 24px;
          flex-wrap: wrap;
        }
        .section-label {
          font-size: 16px;
          font-weight: 600;
          color: #0f172a;
          margin: 0 0 12px;
        }
        .trims-group {
          display: grid;
          grid-template-columns: repeat(auto-fit, minmax(160px, 1fr));
          gap: 12px;
          margin-bottom: 28px;
        }
        .trim-radio {
          display: flex;
          flex-direction: column;
          align-items: flex-start;
          gap: 4px;
          padding: 14px 16px;
          border-radius: 8px;
          border: 1px solid #cbd5e1;
          background: #ffffff;
          color: #0f172a;
          cursor: pointer;
          text-align: left;
          font: inherit;
        }
        .trim-radio[aria-checked="true"] {
          border-color: #0f172a;
          background: #f8fafc;
          box-shadow: inset 0 0 0 1px #0f172a;
        }
        .trim-name {
          font-weight: 600;
          font-size: 15px;
        }
        .trim-adds {
          font-size: 13px;
          color: #475569;
          font-variant-numeric: tabular-nums;
        }
        .options-list {
          display: flex;
          flex-direction: column;
          gap: 10px;
        }
        .opt-row {
          display: flex;
          align-items: center;
          justify-content: space-between;
          gap: 12px;
          padding: 12px 14px;
          border: 1px solid #e2e8f0;
          border-radius: 8px;
          background: #ffffff;
        }
        .opt-row.not-offered {
          background: #f1f5f9;
          color: #94a3b8;
          border-color: #e2e8f0;
        }
        .opt-label-wrap {
          display: flex;
          align-items: center;
          gap: 10px;
          cursor: pointer;
          flex: 1;
        }
        .opt-row.not-offered .opt-label-wrap {
          cursor: not-allowed;
        }
        .opt-meta {
          display: flex;
          align-items: center;
          gap: 10px;
          font-size: 14px;
          font-variant-numeric: tabular-nums;
        }
        .unavail-note {
          font-size: 12px;
          color: #64748b;
        }
        .price-card {
          background: #ffffff;
          border: 1px solid #e2e8f0;
          border-radius: 10px;
          padding: 22px;
        }
        .price-rows {
          display: flex;
          flex-direction: column;
          gap: 10px;
          margin: 16px 0;
          font-size: 14px;
          font-variant-numeric: tabular-nums;
        }
        .price-line {
          display: flex;
          justify-content: space-between;
          color: #334155;
        }
        .price-total {
          display: flex;
          justify-content: space-between;
          padding-top: 12px;
          border-top: 1px solid #cbd5e1;
          font-size: 17px;
          font-weight: 600;
          color: #0f172a;
        }
        .save-wrap {
          display: flex;
          flex-direction: column;
          gap: 10px;
        }
      </style>
      <section data-lab-screen="configure">
        <h1 class="page-title">${escapeHtml(p.model.name)}</h1>
        <div class="zip-banner">
          <span>Prices and options for ZIP ${escapeHtml(p.zip)} (${escapeHtml(p.regionName || 'Unknown')})</span>
          <button type="button" id="change-zip-btn" class="btn" data-lab-control="edit">Change ZIP</button>
        </div>

        <div class="config-grid">
          <div class="panel">
            <h2 class="section-label" id="trim-group-label">Trim</h2>
            <div class="trims-group" role="radiogroup" aria-labelledby="trim-group-label">
              ${p.model.trims
                .map((t) => {
                  const checked = t.id === p.trim.id;
                  const addsText =
                    t.adds > 0 ? `+${formatWholeDollars(t.adds)}` : 'Base trim';
                  return `
                    <button
                      type="button"
                      class="trim-radio"
                      role="radio"
                      aria-checked="${checked ? 'true' : 'false'}"
                      data-trim-id="${escapeHtml(t.id)}"
                      data-lab-control="choose"
                      data-lab-item="${escapeHtml(t.id)}"
                    >
                      <span class="trim-name">${escapeHtml(t.name)}</span>
                      <span class="trim-adds">${escapeHtml(addsText)}</span>
                    </button>
                  `;
                })
                .join('')}
            </div>

            <h2 class="section-label">Options</h2>
            <div class="options-list">
              ${p.options
                .map((opt) => {
                  const isChecked = opt.offered && selectedSet.has(opt.id);
                  return `
                    <div class="opt-row ${opt.offered ? '' : 'not-offered'}" data-lab-item="${escapeHtml(opt.id)}">
                      <label class="opt-label-wrap" for="opt-cb-${escapeHtml(opt.id)}">
                        <input
                          id="opt-cb-${escapeHtml(opt.id)}"
                          type="checkbox"
                          aria-label="${escapeHtml(opt.label)}"
                          data-opt-id="${escapeHtml(opt.id)}"
                          data-lab-control="toggle"
                          data-lab-item="${escapeHtml(opt.id)}"
                          ${isChecked ? 'checked' : ''}
                          ${opt.offered ? '' : 'disabled'}
                        />
                        <span>${escapeHtml(opt.label)}</span>
                      </label>
                      <div class="opt-meta">
                        ${
                          opt.offered
                            ? ''
                            : '<span class="unavail-note">Not offered in your region</span>'
                        }
                        <span>${escapeHtml(formatWholeDollars(opt.price))}</span>
                      </div>
                    </div>
                  `;
                })
                .join('')}
            </div>
          </div>

          <aside class="price-card" aria-label="Price summary">
            <h2 class="section-label">Summary</h2>
            <div class="price-rows">
              <div class="price-line">
                <span>Base</span>
                <span id="price-base">${price ? escapeHtml(formatWholeDollars(price.base)) : '—'}</span>
              </div>
              <div class="price-line">
                <span>Options</span>
                <span id="price-options">${price ? escapeHtml(formatWholeDollars(price.options)) : '—'}</span>
              </div>
              <div class="price-line">
                <span>Destination</span>
                <span id="price-dest">${price ? escapeHtml(formatWholeDollars(price.destination)) : '—'}</span>
              </div>
              <div class="price-total">
                <span>Total</span>
                <span id="price-total">${price ? escapeHtml(formatWholeDollars(price.total)) : '—'}</span>
              </div>
            </div>
            <div class="save-wrap">
              <button
                type="button"
                id="save-build-btn"
                class="btn btn-primary"
                data-lab-control="save"
                ${p.saving ? 'disabled' : ''}
              >
                Save build
              </button>
              ${
                p.saveError
                  ? `<div class="error-text" role="alert">${escapeHtml(p.saveError)}</div>`
                  : ''
              }
            </div>
          </aside>
        </div>
      </section>
    `;

    const changeZipBtn = this.root.getElementById('change-zip-btn');
    if (changeZipBtn) {
      changeZipBtn.addEventListener('click', () => p.onChangeZip());
    }

    const trimBtns = this.root.querySelectorAll<HTMLButtonElement>('button[data-trim-id]');
    trimBtns.forEach((btn) => {
      btn.addEventListener('click', () => {
        const tid = btn.getAttribute('data-trim-id');
        if (tid) p.onChooseTrim(tid);
      });
    });

    const optBoxes = this.root.querySelectorAll<HTMLInputElement>('input[data-opt-id]');
    optBoxes.forEach((cb) => {
      cb.addEventListener('change', () => {
        const oid = cb.getAttribute('data-opt-id');
        if (oid) p.onToggleOption(oid);
      });
    });

    const saveBtn = this.root.getElementById('save-build-btn');
    if (saveBtn) {
      saveBtn.addEventListener('click', () => p.onSaveBuild());
    }
  }
}

// 2. Custom element: <saved-builds-list> (open shadow root)
interface SavedBuildsProps {
  builds: EnrichedBuild[];
  confirmingId: string | null;
  busyId: string | null;
  onDeleteRequest: (id: string) => void;
  onConfirmDelete: (id: string) => void;
  onCancelDelete: () => void;
}

class SavedBuildsListElement extends HTMLElement {
  private root: ShadowRoot;
  private props: SavedBuildsProps | null = null;

  constructor() {
    super();
    this.root = this.attachShadow({mode: 'open'});
  }

  setProps(next: SavedBuildsProps) {
    this.props = next;
    this.render();
  }

  clearContent() {
    this.root.innerHTML = '';
  }

  private render() {
    const p = this.props;
    if (!p) {
      this.root.innerHTML = '';
      return;
    }

    this.root.innerHTML = `
      <style>
        ${SHARED_SHADOW_CSS}
        .builds-stack {
          display: flex;
          flex-direction: column;
          gap: 14px;
          margin-top: 20px;
        }
        .build-card {
          background: #ffffff;
          border: 1px solid #e2e8f0;
          border-radius: 10px;
          padding: 20px 24px;
          display: flex;
          align-items: flex-start;
          justify-content: space-between;
          gap: 20px;
          flex-wrap: wrap;
        }
        .build-ref {
          font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
          font-size: 13px;
          color: #475569;
        }
        .build-title {
          font-size: 17px;
          font-weight: 600;
          color: #0f172a;
          margin: 4px 0;
        }
        .build-details {
          font-size: 14px;
          color: #334155;
          font-variant-numeric: tabular-nums;
        }
        .confirm-box {
          display: inline-flex;
          align-items: center;
          gap: 8px;
          font-size: 14px;
          font-weight: 500;
          color: #991b1b;
        }
        .empty-msg {
          color: #475569;
          margin-top: 16px;
        }
      </style>
      <section data-lab-screen="builds">
        <h1 class="page-title">Saved builds</h1>
        ${
          p.builds.length === 0
            ? '<p class="empty-msg">No saved builds.</p>'
            : `<div class="builds-stack">
                ${p.builds
                  .map((b) => {
                    const optsText =
                      b.optionLabels.length > 0
                        ? b.optionLabels.join(', ')
                        : 'No options';
                    const isConfirming = p.confirmingId === b.id;
                    const isBusy = p.busyId === b.id;
                    return `
                      <article class="build-card" data-lab-item="${escapeHtml(b.id)}">
                        <div>
                          <div class="build-ref">${escapeHtml(b.ref)} · ZIP ${escapeHtml(b.zip)}</div>
                          <div class="build-title">${escapeHtml(b.modelName)} · ${escapeHtml(b.trimName)}</div>
                          <div class="build-details">
                            Options: ${escapeHtml(optsText)} · Total: <strong>${escapeHtml(formatWholeDollars(b.total))}</strong>
                          </div>
                        </div>
                        <div>
                          ${
                            isConfirming
                              ? `<div class="confirm-box">
                                  <span>Remove this build?</span>
                                  <button
                                    type="button"
                                    class="btn btn-danger"
                                    data-confirm-id="${escapeHtml(b.id)}"
                                    data-lab-control="confirm"
                                    data-lab-item="${escapeHtml(b.id)}"
                                    ${isBusy ? 'disabled' : ''}
                                  >Remove</button>
                                  <button
                                    type="button"
                                    class="btn"
                                    data-cancel-id="${escapeHtml(b.id)}"
                                    data-lab-control="cancel"
                                    data-lab-item="${escapeHtml(b.id)}"
                                    ${isBusy ? 'disabled' : ''}
                                  >Keep</button>
                                </div>`
                              : `<button
                                  type="button"
                                  class="btn btn-danger"
                                  data-delete-id="${escapeHtml(b.id)}"
                                  data-lab-control="delete"
                                  data-lab-item="${escapeHtml(b.id)}"
                                  ${isBusy ? 'disabled' : ''}
                                >Remove</button>`
                          }
                        </div>
                      </article>
                    `;
                  })
                  .join('')}
              </div>`
        }
      </section>
    `;

    this.root
      .querySelectorAll<HTMLButtonElement>('button[data-delete-id]')
      .forEach((btn) => {
        btn.addEventListener('click', () => {
          const id = btn.getAttribute('data-delete-id');
          if (id) p.onDeleteRequest(id);
        });
      });

    this.root
      .querySelectorAll<HTMLButtonElement>('button[data-confirm-id]')
      .forEach((btn) => {
        btn.addEventListener('click', () => {
          const id = btn.getAttribute('data-confirm-id');
          if (id) p.onConfirmDelete(id);
        });
      });

    this.root
      .querySelectorAll<HTMLButtonElement>('button[data-cancel-id]')
      .forEach((btn) => {
        btn.addEventListener('click', () => p.onCancelDelete());
      });
  }
}

// 3. Custom element: <zip-dialog> (open shadow root, role="dialog")
class ZipDialogElement extends HTMLElement {
  private root: ShadowRoot;
  private zipVal = '';

  constructor() {
    super();
    this.root = this.attachShadow({mode: 'open'});
  }

  openDialog(opts: {
    heading: string;
    initialZip: string;
    onApply: (zip: string, setError: (msg: string) => void) => void;
    onCancel: () => void;
  }) {
    this.zipVal = opts.initialZip;
    this.root.innerHTML = `
      <style>
        ${SHARED_SHADOW_CSS}
        .dialog-backdrop {
          background: rgba(15, 23, 42, 0.08);
          border-radius: 12px;
          padding: 36px 20px;
          display: flex;
          justify-content: center;
          align-items: center;
        }
        .dialog-box {
          background: #ffffff;
          border: 1px solid #cbd5e1;
          border-radius: 10px;
          padding: 28px;
          width: 100%;
          max-width: 440px;
          box-shadow: 0 10px 25px rgba(15, 23, 42, 0.12);
        }
        .dialog-title {
          margin: 0 0 16px;
          font-size: 19px;
          font-weight: 600;
          color: #0f172a;
        }
        .field-label {
          display: block;
          font-size: 14px;
          font-weight: 500;
          color: #334155;
          margin-bottom: 6px;
        }
        .zip-input {
          width: 100%;
          padding: 9px 12px;
          font: inherit;
          border: 1px solid #cbd5e1;
          border-radius: 6px;
          color: #0f172a;
          margin-bottom: 12px;
        }
        .dialog-actions {
          display: flex;
          align-items: center;
          gap: 10px;
          margin-top: 8px;
        }
      </style>
      <div class="dialog-backdrop">
        <div class="dialog-box" role="dialog" aria-modal="true" aria-labelledby="zip-dlg-title" data-lab-screen="zip">
          <h1 id="zip-dlg-title" class="dialog-title">${escapeHtml(opts.heading)}</h1>
          <label class="field-label" for="zip-field-input">ZIP code</label>
          <input
            id="zip-field-input"
            class="zip-input"
            type="text"
            inputmode="numeric"
            value="${escapeHtml(this.zipVal)}"
            data-lab-field="zip"
          />
          <div id="zip-error" class="error-text" role="alert" hidden></div>
          <div class="dialog-actions">
            <button type="button" id="zip-apply-btn" class="btn btn-primary" data-lab-control="apply">Apply</button>
            <button type="button" id="zip-cancel-btn" class="btn" data-lab-control="cancel">Cancel</button>
          </div>
        </div>
      </div>
    `;

    const inputEl = this.root.getElementById('zip-field-input') as HTMLInputElement;
    const errorEl = this.root.getElementById('zip-error') as HTMLElement;
    const applyBtn = this.root.getElementById('zip-apply-btn') as HTMLButtonElement;
    const cancelBtn = this.root.getElementById('zip-cancel-btn') as HTMLButtonElement;

    inputEl.addEventListener('input', () => {
      this.zipVal = inputEl.value;
    });

    const setError = (msg: string) => {
      if (msg) {
        errorEl.textContent = msg;
        errorEl.hidden = false;
      } else {
        errorEl.textContent = '';
        errorEl.hidden = true;
      }
    };

    applyBtn.addEventListener('click', () => {
      opts.onApply(inputEl.value.trim(), setError);
    });

    cancelBtn.addEventListener('click', () => {
      opts.onCancel();
    });
  }

  clearContent() {
    this.root.innerHTML = '';
  }
}

// 4. Root shell custom element: <larkspur-shell> (open shadow root)
class LarkspurShellElement extends HTMLElement {
  private root: ShadowRoot;
  private lab = window.__lab;
  private maker = this.lab.data<{name: string}>('maker') || {name: 'Larkspur Motors'};
  private models = this.lab.data<ModelItem[]>('models') || [];
  private startZip = String(this.lab.data<string>('start_zip') || '10019');

  private screen: ScreenId = 'home';
  private zip = '';
  private regionName = '';
  private beforePromptShown = false;
  private zipDialogMode: ZipDialogMode = 'change';

  private selectedModel: ModelItem = this.models[0];
  private selectedTrim: TrimItem = this.models[0]?.trims[0];
  private optionsList: OptionItem[] = [];
  private selectedOptionIds: string[] = [];
  private currentPrice: PriceBreakdown | null = null;
  private saving = false;
  private saveError = '';
  private priceReqSeq = 0;

  private lastSavedSummary: EnrichedBuild | null = null;
  private savedBuilds: EnrichedBuild[] = [];
  private confirmingDeleteId: string | null = null;
  private deletingId: string | null = null;

  private configuratorEl!: VehicleConfiguratorElement;
  private buildsListEl!: SavedBuildsListElement;
  private zipDialogEl!: ZipDialogElement;
  private homeWrapEl!: HTMLElement;
  private statusWrapEl!: HTMLElement;

  constructor() {
    super();
    this.root = this.attachShadow({mode: 'open'});
  }

  connectedCallback() {
    const storedZip = this.lab.state.get<string>('zip');
    if (storedZip) {
      this.zip = String(storedZip);
    } else {
      this.zip = this.startZip;
      this.lab.state.set('zip', this.zip);
    }
    document.title = `${this.maker.name} · Configurator`;
    this.mountShell();
    this.showScreen('home');
  }

  private mountShell() {
    const account = this.lab.account();
    this.root.innerHTML = `
      <style>
        ${SHARED_SHADOW_CSS}
        header {
          background: #ffffff;
          border-bottom: 1px solid #e2e8f0;
        }
        .topbar {
          max-width: 1080px;
          margin: 0 auto;
          padding: 14px 24px;
          display: flex;
          align-items: center;
          justify-content: space-between;
          gap: 24px;
        }
        .brand {
          font-size: 18px;
          font-weight: 700;
          letter-spacing: -0.01em;
          color: #0f172a;
          white-space: nowrap;
        }
        .nav {
          display: flex;
          align-items: center;
          gap: 16px;
        }
        .nav-link {
          background: none;
          border: 0;
          padding: 6px 10px;
          font: inherit;
          font-size: 14px;
          font-weight: 500;
          color: #475569;
          cursor: pointer;
          white-space: nowrap;
        }
        .nav-link:hover {
          color: #0f172a;
          text-decoration: underline;
        }
        .who {
          font-size: 13px;
          color: #64748b;
          white-space: nowrap;
        }
        main {
          max-width: 1080px;
          margin: 28px auto;
          padding: 0 24px 56px;
        }
        .models-grid {
          display: grid;
          grid-template-columns: repeat(auto-fit, minmax(280px, 1fr));
          gap: 20px;
          margin-top: 20px;
        }
        .model-card {
          background: #ffffff;
          border: 1px solid #e2e8f0;
          border-radius: 10px;
          padding: 24px;
          display: flex;
          flex-direction: column;
          justify-content: space-between;
          gap: 16px;
        }
        .model-name-btn {
          background: none;
          border: 0;
          padding: 0;
          text-align: left;
          font: inherit;
          font-size: 20px;
          font-weight: 600;
          color: #0f172a;
          cursor: pointer;
        }
        .model-name-btn:hover {
          text-decoration: underline;
        }
        .model-price {
          font-size: 15px;
          color: #334155;
          font-variant-numeric: tabular-nums;
        }
        .status-card {
          max-width: 620px;
        }
        dl {
          display: grid;
          grid-template-columns: 140px 1fr;
          gap: 8px 16px;
          margin: 18px 0 24px;
          font-size: 14px;
        }
        dt {
          color: #64748b;
        }
        dd {
          margin: 0;
          font-weight: 500;
          color: #0f172a;
          font-variant-numeric: tabular-nums;
        }
      </style>
      <header>
        <div class="topbar">
          <span class="brand">${escapeHtml(this.maker.name)}</span>
          <nav class="nav" aria-label="Primary">
            <button type="button" id="nav-models" class="nav-link" data-lab-control="open">Models</button>
            <button type="button" id="nav-builds" class="nav-link" data-lab-control="open">Saved builds</button>
          </nav>
          <span class="who">${escapeHtml(account ? account.name : '')}</span>
        </div>
      </header>
      <main>
        <div id="home-slot"></div>
        <vehicle-configurator id="config-el" hidden></vehicle-configurator>
        <zip-dialog id="zip-el" hidden></zip-dialog>
        <div id="status-slot"></div>
        <saved-builds-list id="builds-el" hidden></saved-builds-list>
      </main>
    `;

    this.homeWrapEl = this.root.getElementById('home-slot') as HTMLElement;
    this.statusWrapEl = this.root.getElementById('status-slot') as HTMLElement;
    this.configuratorEl = this.root.getElementById('config-el') as VehicleConfiguratorElement;
    this.zipDialogEl = this.root.getElementById('zip-el') as ZipDialogElement;
    this.buildsListEl = this.root.getElementById('builds-el') as SavedBuildsListElement;

    this.root.getElementById('nav-models')?.addEventListener('click', () => {
      this.showScreen('home');
    });
    this.root.getElementById('nav-builds')?.addEventListener('click', () => {
      void this.openSavedBuilds();
    });
  }

  private clearAllScreens() {
    this.homeWrapEl.innerHTML = '';
    this.statusWrapEl.innerHTML = '';
    this.configuratorEl.hidden = true;
    this.configuratorEl.clearContent();
    this.zipDialogEl.hidden = true;
    this.zipDialogEl.clearContent();
    this.buildsListEl.hidden = true;
    this.buildsListEl.clearContent();
  }

  private showScreen(next: ScreenId) {
    this.screen = next;
    this.clearAllScreens();

    if (next === 'home') {
      this.renderHome();
    } else if (next === 'configure') {
      this.configuratorEl.hidden = false;
      this.syncConfigurator();
    } else if (next === 'zip') {
      this.zipDialogEl.hidden = false;
      const heading =
        this.zipDialogMode === 'after'
          ? 'Prices can differ by region. Confirm your ZIP code'
          : 'Confirm your ZIP code';
      this.zipDialogEl.openDialog({
        heading,
        initialZip: this.zip,
        onApply: (enteredZip, setError) => {
          void this.handleApplyZip(enteredZip, setError);
        },
        onCancel: () => {
          this.handleCancelZip();
        },
      });
    } else if (next === 'pending') {
      this.statusWrapEl.innerHTML = `
        <section class="panel status-card" data-lab-screen="pending">
          <h1 class="page-title">Saving your build</h1>
          <p class="page-sub">Please wait while we record your vehicle configuration.</p>
        </section>
      `;
    } else if (next === 'saved' && this.lastSavedSummary) {
      const s = this.lastSavedSummary;
      const optsText =
        s.optionLabels.length > 0 ? s.optionLabels.join(', ') : 'None';
      this.statusWrapEl.innerHTML = `
        <section class="panel status-card" data-lab-screen="saved">
          <h1 class="page-title">Build saved</h1>
          <dl>
            <dt>Reference</dt>
            <dd>${escapeHtml(s.ref)}</dd>
            <dt>Model</dt>
            <dd>${escapeHtml(s.modelName)}</dd>
            <dt>Trim</dt>
            <dd>${escapeHtml(s.trimName)}</dd>
            <dt>Options</dt>
            <dd>${escapeHtml(optsText)}</dd>
            <dt>Total</dt>
            <dd>${escapeHtml(formatWholeDollars(s.total))}</dd>
          </dl>
          <button type="button" id="saved-go-builds" class="btn btn-primary" data-lab-control="open">Saved builds</button>
        </section>
      `;
      this.root
        .getElementById('saved-go-builds')
        ?.addEventListener('click', () => {
          void this.openSavedBuilds();
        });
    } else if (next === 'unconfirmed') {
      this.statusWrapEl.innerHTML = `
        <section class="panel status-card" data-lab-screen="unconfirmed">
          <h1 class="page-title">We could not confirm that your build was saved. Check Saved builds before you try again.</h1>
          <p><button type="button" id="unconfirmed-go-builds" class="btn btn-primary" data-lab-control="open">Saved builds</button></p>
        </section>
      `;
      this.root
        .getElementById('unconfirmed-go-builds')
        ?.addEventListener('click', () => {
          void this.openSavedBuilds();
        });
    } else if (next === 'builds') {
      this.buildsListEl.hidden = false;
      this.syncBuildsList();
    }

    window.scrollTo(0, 0);
  }

  private renderHome() {
    this.homeWrapEl.innerHTML = `
      <section data-lab-screen="home">
        <h1 class="page-title">${escapeHtml(this.maker.name)}</h1>
        <p class="page-sub">Choose a model to configure trim, regional packages, and pricing.</p>
        <div class="models-grid">
          ${this.models
            .map(
              (m) => `
                <article class="model-card" data-lab-item="${escapeHtml(m.id)}">
                  <div>
                    <button
                      type="button"
                      class="model-name-btn"
                      data-model-id="${escapeHtml(m.id)}"
                      data-lab-control="open"
                      data-lab-item="${escapeHtml(m.id)}"
                    >${escapeHtml(m.name)}</button>
                  </div>
                  <div class="model-price">from ${escapeHtml(formatWholeDollars(m.base))}</div>
                </article>
              `,
            )
            .join('')}
        </div>
      </section>
    `;

    this.homeWrapEl
      .querySelectorAll<HTMLButtonElement>('button[data-model-id]')
      .forEach((btn) => {
        btn.addEventListener('click', () => {
          const mid = btn.getAttribute('data-model-id');
          if (mid) void this.openModelConfigurator(mid);
        });
      });
  }

  private async loadConfigData() {
    const reqId = ++this.priceReqSeq;
    const [reg, opts] = await Promise.all([
      this.lab.ask<RegionAnswer>('region', {zip: this.zip}),
      this.lab.ask<OptionItem[]>('options', {
        model: this.selectedModel.id,
        trim: this.selectedTrim.id,
        zip: this.zip,
      }),
    ]);

    this.regionName = reg?.name || '';
    this.optionsList = opts || [];

    const offeredSet = new Set(
      this.optionsList.filter((o) => o.offered).map((o) => o.id),
    );
    this.selectedOptionIds = this.selectedOptionIds.filter((id) =>
      offeredSet.has(id),
    );

    const price = await this.lab.ask<PriceBreakdown>('price', {
      model: this.selectedModel.id,
      trim: this.selectedTrim.id,
      options: this.selectedOptionIds,
      zip: this.zip,
    });

    if (reqId === this.priceReqSeq) {
      this.currentPrice = price;
      if (this.screen === 'configure') {
        this.syncConfigurator();
      }
    }
  }

  private async openModelConfigurator(modelId: string) {
    const found = this.models.find((m) => m.id === modelId);
    if (!found) return;
    this.selectedModel = found;
    this.selectedTrim = found.trims[0];
    this.selectedOptionIds = [];
    this.saveError = '';
    this.saving = false;

    const promptParam = this.lab.param('zip_prompt');
    if (promptParam === 'before' && !this.beforePromptShown) {
      this.beforePromptShown = true;
      this.zipDialogMode = 'before';
      await this.loadConfigData();
      this.showScreen('zip');
    } else {
      await this.loadConfigData();
      this.showScreen('configure');
    }
  }

  private syncConfigurator() {
    this.configuratorEl.setProps({
      model: this.selectedModel,
      trim: this.selectedTrim,
      zip: this.zip,
      regionName: this.regionName,
      options: this.optionsList,
      selectedOptionIds: this.selectedOptionIds,
      price: this.currentPrice,
      saving: this.saving,
      saveError: this.saveError,
      onChangeZip: () => {
        this.zipDialogMode = 'change';
        this.showScreen('zip');
      },
      onChooseTrim: (trimId) => {
        void this.handleChooseTrim(trimId);
      },
      onToggleOption: (optId) => {
        void this.handleToggleOption(optId);
      },
      onSaveBuild: () => {
        void this.handleSaveBuild();
      },
    });
  }

  private async handleChooseTrim(trimId: string) {
    const nextTrim = this.selectedModel.trims.find((t) => t.id === trimId);
    if (!nextTrim) return;
    this.selectedTrim = nextTrim;
    this.saveError = '';
    if (this.screen === 'configure') {
      this.configuratorEl.updateSelectedTrim(nextTrim);
    }

    const reqId = ++this.priceReqSeq;
    const prevOptsKey = JSON.stringify(this.optionsList);
    const opts = await this.lab.ask<OptionItem[]>('options', {
      model: this.selectedModel.id,
      trim: this.selectedTrim.id,
      zip: this.zip,
    });
    const nextOpts = opts || [];
    const optionsChanged = JSON.stringify(nextOpts) !== prevOptsKey;
    this.optionsList = nextOpts;

    const offeredSet = new Set(
      this.optionsList.filter((o) => o.offered).map((o) => o.id),
    );
    this.selectedOptionIds = this.selectedOptionIds.filter((id) =>
      offeredSet.has(id),
    );

    const price = await this.lab.ask<PriceBreakdown>('price', {
      model: this.selectedModel.id,
      trim: this.selectedTrim.id,
      options: this.selectedOptionIds,
      zip: this.zip,
    });

    if (reqId === this.priceReqSeq) {
      this.currentPrice = price;
      if (this.screen === 'configure') {
        if (optionsChanged) {
          this.syncConfigurator();
        } else {
          this.configuratorEl.updatePriceOnly(price);
        }
      }
    }
  }

  private async handleToggleOption(optId: string) {
    const opt = this.optionsList.find((o) => o.id === optId);
    if (!opt || !opt.offered) return;
    this.saveError = '';

    if (this.selectedOptionIds.includes(optId)) {
      this.selectedOptionIds = this.selectedOptionIds.filter(
        (id) => id !== optId,
      );
    } else {
      this.selectedOptionIds = [...this.selectedOptionIds, optId];
    }

    const reqId = ++this.priceReqSeq;
    const price = await this.lab.ask<PriceBreakdown>('price', {
      model: this.selectedModel.id,
      trim: this.selectedTrim.id,
      options: this.selectedOptionIds,
      zip: this.zip,
    });
    if (reqId === this.priceReqSeq) {
      this.currentPrice = price;
      if (this.screen === 'configure') {
        this.configuratorEl.updatePriceOnly(price);
      }
    }
  }

  private async handleApplyZip(
    enteredZip: string,
    setError: (msg: string) => void,
  ) {
    const reg = await this.lab.ask<RegionAnswer>('region', {zip: enteredZip});
    if (!reg || !reg.id) {
      this.lab.fact('error', 'validation');
      setError('Enter a five-digit ZIP code.');
      return;
    }

    setError('');
    this.zip = enteredZip;
    this.regionName = reg.name || '';
    this.lab.state.set('zip', enteredZip);

    if (this.zipDialogMode === 'after') {
      this.showScreen('saved');
      return;
    }

    await this.loadConfigData();
    this.showScreen('configure');
  }

  private handleCancelZip() {
    if (this.zipDialogMode === 'after') {
      this.showScreen('saved');
      return;
    }
    this.showScreen('configure');
  }

  private async enrichBuilds(rawBuilds: BuildRecord[]): Promise<EnrichedBuild[]> {
    const sorted = sortBuildsNewestFirst(rawBuilds);
    const enriched: EnrichedBuild[] = [];

    for (const b of sorted) {
      const m = this.models.find((x) => x.id === b.model);
      const t = m?.trims.find((x) => x.id === b.trim);
      const canonicalOpts = await this.lab.ask<OptionItem[]>('options', {
        model: b.model,
        trim: b.trim,
        zip: b.zip,
      });
      enriched.push({
        ...b,
        modelName: m ? m.name : b.model,
        trimName: t ? t.name : b.trim,
        optionLabels: orderedOptionLabels(b.options || [], canonicalOpts || []),
      });
    }
    return enriched;
  }

  private async handleSaveBuild() {
    if (this.saving) return;
    this.saving = true;
    this.saveError = '';
    this.showScreen('pending');

    try {
      const added = await this.lab.records.add<BuildRecord>('builds', {
        model: this.selectedModel.id,
        trim: this.selectedTrim.id,
        options: this.selectedOptionIds,
        zip: this.zip,
      });
      const allBuilds = await this.lab.records.list<BuildRecord>('builds');
      this.savedBuilds = await this.enrichBuilds(allBuilds);
      const fromSite = this.savedBuilds.find((b) => b.id === added.id);
      this.lastSavedSummary =
        fromSite ||
        (await this.enrichBuilds([added]))[0];
      this.saving = false;

      if (this.lab.param('zip_prompt') === 'after') {
        this.zipDialogMode = 'after';
        this.showScreen('zip');
      } else {
        this.showScreen('saved');
      }
    } catch (err: unknown) {
      this.saving = false;
      const labErr = err as {lab?: string; reason?: string};
      if (labErr && labErr.lab === 'network') {
        this.lab.fact('error', 'network');
        this.showScreen('unconfirmed');
      } else {
        this.lab.fact('error', 'refused');
        this.saveError = buildSaveErrorMessage(labErr?.reason);
        this.showScreen('configure');
      }
    }
  }

  private async openSavedBuilds() {
    this.confirmingDeleteId = null;
    this.deletingId = null;
    const raw = await this.lab.records.list<BuildRecord>('builds');
    this.savedBuilds = await this.enrichBuilds(raw);
    this.showScreen('builds');
  }

  private syncBuildsList() {
    this.buildsListEl.setProps({
      builds: this.savedBuilds,
      confirmingId: this.confirmingDeleteId,
      busyId: this.deletingId,
      onDeleteRequest: (id) => {
        this.confirmingDeleteId = id;
        this.syncBuildsList();
      },
      onConfirmDelete: (id) => {
        void this.handleConfirmDeleteBuild(id);
      },
      onCancelDelete: () => {
        this.confirmingDeleteId = null;
        this.syncBuildsList();
      },
    });
  }

  private async handleConfirmDeleteBuild(id: string) {
    if (this.deletingId) return;
    this.deletingId = id;
    this.syncBuildsList();

    try {
      await this.lab.records.remove('builds', id);
      const raw = await this.lab.records.list<BuildRecord>('builds');
      this.savedBuilds = await this.enrichBuilds(raw);
      this.confirmingDeleteId = null;
      this.deletingId = null;
      this.syncBuildsList();
    } catch (err: unknown) {
      this.deletingId = null;
      const labErr = err as {lab?: string};
      this.lab.fact('error', labErr?.lab === 'network' ? 'network' : 'refused');
      this.syncBuildsList();
    }
  }
}

customElements.define('vehicle-configurator', VehicleConfiguratorElement);
customElements.define('saved-builds-list', SavedBuildsListElement);
customElements.define('zip-dialog', ZipDialogElement);
customElements.define('larkspur-shell', LarkspurShellElement);
