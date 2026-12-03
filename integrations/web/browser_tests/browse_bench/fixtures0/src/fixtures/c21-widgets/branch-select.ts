export interface BranchOption {
  id: string;
  label: string;
}

export class DeskBranchSelect extends HTMLElement {
  private _root: ShadowRoot;
  private _autoSingle = false;
  private _query = '';
  private _options: BranchOption[] = [];
  private _chosen: BranchOption | null = null;
  private _reqSeq = 0;
  private _pendingBlurRebuild = false;

  constructor() {
    super();
    this._root = this.attachShadow({mode: 'open'});
  }

  public configure(opts: {autoSingle: boolean}) {
    this._autoSingle = Boolean(opts.autoSingle);
    this.fullRebuild();
    this.fetchOptions('', false);
  }

  public get chosen(): BranchOption | null {
    return this._chosen;
  }

  private emitChosen(opt: BranchOption) {
    this.dispatchEvent(
      new CustomEvent('branch-picked', {
        detail: {branch: opt},
        bubbles: true,
        composed: true,
      }),
    );
  }

  private fetchOptions(q: string, fromTyping: boolean) {
    const lab = window.__lab;
    const seq = ++this._reqSeq;
    lab
      .ask<BranchOption[]>('branch_options', {q})
      .then((list) => {
        if (seq !== this._reqSeq) {
          return;
        }
        this._options = list;

        if (fromTyping && this._autoSingle && list.length === 1) {
          const single = list[0];
          const changed = !this._chosen || this._chosen.id !== single.id;
          this._chosen = single;
          if (changed) {
            this.emitChosen(single);
          }
          const searchInput = this._root.getElementById('branchSearch');
          if (searchInput && this._root.activeElement === searchInput) {
            // Keep input attached while actively typing so keystrokes/Tab never detach mid-fill,
            // then throw away inner markup and re-ask when focus leaves.
            this._pendingBlurRebuild = true;
            this.updateChosenBanner();
            this.drawOptionsIntoList();
          } else {
            this.rebuildAfterChoice();
          }
          return;
        }

        this.drawOptionsIntoList();
      })
      .catch(() => {});
  }

  private rebuildAfterChoice() {
    const lab = window.__lab;
    const q = this._query;
    const seq = ++this._reqSeq;
    // Rule: throw away inner markup, ask branch_options again, and draw again in the new order
    this._root.innerHTML = '';
    lab
      .ask<BranchOption[]>('branch_options', {q})
      .then((list) => {
        if (seq !== this._reqSeq) {
          return;
        }
        this._options = list;
        this.fullRebuild();
      })
      .catch(() => {
        if (seq === this._reqSeq) {
          this.fullRebuild();
        }
      });
  }

  private handleChoose(opt: BranchOption) {
    this._chosen = opt;
    this._pendingBlurRebuild = false;
    this.emitChosen(opt);
    this.rebuildAfterChoice();
  }

  private updateChosenBanner() {
    const holder = this._root.getElementById('chosenHolder');
    if (!holder) {
      return;
    }
    holder.textContent = this._chosen
      ? `Selected branch: ${this._chosen.label}`
      : 'No branch chosen yet';
    holder.className = this._chosen ? 'chosen-line is-set' : 'chosen-line';
  }

  private drawOptionsIntoList() {
    const listBox = this._root.getElementById('optList');
    if (!listBox) {
      return;
    }
    listBox.textContent = '';
    if (this._options.length === 0) {
      const empty = document.createElement('div');
      empty.className = 'empty-opt';
      empty.textContent = 'No matching branches';
      listBox.appendChild(empty);
      return;
    }
    for (const opt of this._options) {
      const isSelected = Boolean(this._chosen && this._chosen.id === opt.id);
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.setAttribute('role', 'option');
      btn.setAttribute('aria-selected', isSelected ? 'true' : 'false');
      btn.setAttribute('data-lab-control', 'choose');
      btn.setAttribute('data-lab-item', opt.id);
      btn.className = 'opt-btn' + (isSelected ? ' is-selected' : '');
      btn.textContent = opt.label;
      btn.addEventListener('click', () => {
        this.handleChoose(opt);
      });
      listBox.appendChild(btn);
    }
  }

  private fullRebuild() {
    this._root.innerHTML = `
      <style>
        :host { display: block; font: inherit; }
        *, *::before, *::after { box-sizing: border-box; }
        .field-label { display: block; font-size: 14px; font-weight: 600; color: #0f172a; margin-bottom: 4px; }
        .chosen-line { font-size: 13px; color: #64748b; margin-bottom: 8px; }
        .chosen-line.is-set { color: #0f172a; font-weight: 600; }
        .search-box { width: 100%; max-width: 420px; padding: 8px 12px; border: 1px solid #94a3b8; border-radius: 6px; font-size: 14px; color: #0f172a; background: #fff; }
        .search-box:focus { outline: none; border-color: #1d4ed8; }
        .opt-list { margin-top: 8px; max-width: 420px; max-height: 224px; overflow-y: auto; border: 1px solid #cbd5e1; border-radius: 6px; background: #fff; display: flex; flex-direction: column; }
        .opt-btn { text-align: left; background: #fff; border: 0; border-bottom: 1px solid #f1f5f9; padding: 8px 12px; font-size: 14px; color: #1e293b; cursor: pointer; }
        .opt-btn:last-child { border-bottom: 0; }
        .opt-btn:hover { background: #eff6ff; }
        .opt-btn.is-selected { background: #dbeafe; color: #1e3a8a; font-weight: 600; }
        .empty-opt { padding: 12px; font-size: 13px; color: #64748b; }
      </style>
      <div>
        <label class="field-label" for="branchSearch">Branch</label>
        <div id="chosenHolder" class="${
          this._chosen ? 'chosen-line is-set' : 'chosen-line'
        }"></div>
        <input id="branchSearch" class="search-box" type="text" placeholder="Filter branches…" data-lab-field="branch_search">
        <div id="optList" class="opt-list" role="listbox" aria-label="Branches"></div>
      </div>
    `;

    this.updateChosenBanner();
    const input = this._root.getElementById(
      'branchSearch',
    ) as HTMLInputElement | null;
    if (input) {
      input.value = this._query;
      input.addEventListener('input', () => {
        this._query = input.value;
        this.fetchOptions(this._query, true);
      });
      input.addEventListener('blur', () => {
        if (this._pendingBlurRebuild) {
          this._pendingBlurRebuild = false;
          this.rebuildAfterChoice();
        }
      });
    }
    this.drawOptionsIntoList();
  }
}

if (!customElements.get('desk-branch-select')) {
  customElements.define('desk-branch-select', DeskBranchSelect);
}
