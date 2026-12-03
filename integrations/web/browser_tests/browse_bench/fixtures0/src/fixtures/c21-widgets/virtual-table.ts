import {
  computeVirtualSlice,
  scrollTopForActiveRow,
} from '../../lib/lab-helpers';

export interface CaseRow {
  id: string;
  label: string;
  owner: string;
  amount: number;
}

interface PooledRowNodes {
  root: HTMLDivElement;
  checkbox: HTMLInputElement;
  labelCell: HTMLSpanElement;
  ownerCell: HTMLSpanElement;
  amountCell: HTMLSpanElement;
  rowIndex: number;
}

const ROW_HEIGHT = 40;
const VIEWPORT_HEIGHT = 480;
const POOL_SIZE = 30;

export class DeskVirtualTable extends HTMLElement {
  private _root: ShadowRoot;
  private _rows: CaseRow[] = [];
  private _selectedIds = new Set<string>();
  private _activeIndex = 0;
  private _pool: PooledRowNodes[] = [];
  private _viewportEl: HTMLDivElement | null = null;
  private _sliceEl: HTMLDivElement | null = null;
  private _runwayEl: HTMLDivElement | null = null;

  constructor() {
    super();
    this._root = this.attachShadow({mode: 'open'});
    this.buildShell();
  }

  public setRows(rows: CaseRow[]) {
    this._rows = rows;
    this._activeIndex = 0;
    this._selectedIds.clear();
    if (this._runwayEl) {
      this._runwayEl.style.height = `${rows.length * ROW_HEIGHT}px`;
    }
    if (this._viewportEl) {
      this._viewportEl.scrollTop = 0;
    }
    this.syncPool();
    this.emitSelection();
  }

  public get selectedIds(): string[] {
    return Array.from(this._selectedIds);
  }

  public focusTable() {
    this._viewportEl?.focus();
  }

  private emitSelection() {
    this.dispatchEvent(
      new CustomEvent('selection-change', {
        detail: {count: this._selectedIds.size, ids: this.selectedIds},
        bubbles: true,
        composed: true,
      }),
    );
  }

  private toggleRowById(rowId: string) {
    if (this._selectedIds.has(rowId)) {
      this._selectedIds.delete(rowId);
    } else {
      this._selectedIds.add(rowId);
    }
    this.syncPool();
    this.emitSelection();
  }

  private moveActiveTo(nextIndex: number) {
    if (this._rows.length === 0 || !this._viewportEl) {
      return;
    }
    const clamped = Math.max(0, Math.min(this._rows.length - 1, nextIndex));
    this._activeIndex = clamped;
    const nextScrollTop = scrollTopForActiveRow(
      clamped,
      this._viewportEl.scrollTop,
      ROW_HEIGHT,
      VIEWPORT_HEIGHT,
    );
    if (nextScrollTop !== this._viewportEl.scrollTop) {
      this._viewportEl.scrollTop = nextScrollTop;
    }
    this.syncPool();
  }

  private buildShell() {
    this._root.innerHTML = `
      <style>
        :host { display: block; font: inherit; }
        *, *::before, *::after { box-sizing: border-box; }
        .tbl-wrap { border: 1px solid #cbd5e1; border-radius: 8px; overflow: hidden; background: #fff; }
        .tbl-head { display: grid; grid-template-columns: 48px 1fr 140px 120px; align-items: center; height: 38px; padding: 0 14px; background: #f8fafc; border-bottom: 1px solid #cbd5e1; font-size: 12px; font-weight: 600; color: #475569; }
        .tbl-head .amt-h { text-align: right; }
        .viewport { position: relative; height: ${VIEWPORT_HEIGHT}px; overflow-y: auto; outline: none; }
        .viewport:focus-visible { box-shadow: inset 0 0 0 2px #93c5fd; }
        .runway { position: relative; width: 100%; }
        .slice { position: absolute; top: 0; left: 0; right: 0; will-change: transform; }
        .v-row { display: grid; grid-template-columns: 48px 1fr 140px 120px; align-items: center; height: ${ROW_HEIGHT}px; padding: 0 14px; border-bottom: 1px solid #f1f5f9; font-size: 14px; color: #0f172a; background: #fff; user-select: none; }
        .v-row.is-ticked { background: #f0f9ff; }
        .v-row.is-active { outline: 2px solid #1d4ed8; outline-offset: -2px; background: #eff6ff; z-index: 1; position: relative; }
        .cb-cell { display: flex; align-items: center; }
        .row-cb { width: 16px; height: 16px; cursor: pointer; accent-color: #1d4ed8; }
        .lbl-cell { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; padding-right: 12px; font-variant-numeric: tabular-nums; }
        .own-cell { color: #475569; white-space: nowrap; }
        .amt-cell { text-align: right; font-variant-numeric: tabular-nums; font-weight: 500; }
      </style>
      <div class="tbl-wrap">
        <div class="tbl-head" role="row">
          <span>Pick</span>
          <span>Case</span>
          <span>Owner</span>
          <span class="amt-h">Amount</span>
        </div>
        <div id="viewport" class="viewport" tabindex="0" role="grid" aria-label="Cases">
          <div id="runway" class="runway">
            <div id="slice" class="slice"></div>
          </div>
        </div>
      </div>
    `;

    this._viewportEl = this._root.getElementById('viewport') as HTMLDivElement;
    this._runwayEl = this._root.getElementById('runway') as HTMLDivElement;
    this._sliceEl = this._root.getElementById('slice') as HTMLDivElement;

    this._pool = [];
    for (let i = 0; i < POOL_SIZE; i++) {
      const root = document.createElement('div');
      root.setAttribute('role', 'row');
      root.className = 'v-row';

      const cbWrap = document.createElement('span');
      cbWrap.className = 'cb-cell';
      const checkbox = document.createElement('input');
      checkbox.type = 'checkbox';
      checkbox.tabIndex = -1;
      checkbox.className = 'row-cb';
      checkbox.setAttribute('aria-label', 'Select case');
      checkbox.setAttribute('data-lab-control', 'select');
      cbWrap.appendChild(checkbox);

      const labelCell = document.createElement('span');
      labelCell.className = 'lbl-cell';
      const ownerCell = document.createElement('span');
      ownerCell.className = 'own-cell';
      const amountCell = document.createElement('span');
      amountCell.className = 'amt-cell';

      root.appendChild(cbWrap);
      root.appendChild(labelCell);
      root.appendChild(ownerCell);
      root.appendChild(amountCell);

      const entry: PooledRowNodes = {
        root,
        checkbox,
        labelCell,
        ownerCell,
        amountCell,
        rowIndex: -1,
      };

      checkbox.addEventListener('click', (e) => {
        e.stopPropagation();
        const row = this._rows[entry.rowIndex];
        if (!row) {
          return;
        }
        this._activeIndex = entry.rowIndex;
        this.toggleRowById(row.id);
        this._viewportEl?.focus();
      });

      root.addEventListener('click', () => {
        if (entry.rowIndex >= 0 && entry.rowIndex < this._rows.length) {
          this._activeIndex = entry.rowIndex;
          this.syncPool();
          this._viewportEl?.focus();
        }
      });

      this._pool.push(entry);
      this._sliceEl.appendChild(root);
    }

    this._viewportEl.addEventListener(
      'scroll',
      () => {
        this.syncPool();
      },
      {passive: true},
    );

    this._viewportEl.addEventListener('keydown', (e: KeyboardEvent) => {
      if (this._rows.length === 0) {
        return;
      }
      if (e.key === 'ArrowDown') {
        e.preventDefault();
        this.moveActiveTo(this._activeIndex + 1);
      } else if (e.key === 'ArrowUp') {
        e.preventDefault();
        this.moveActiveTo(this._activeIndex - 1);
      } else if (e.key === 'PageDown') {
        e.preventDefault();
        this.moveActiveTo(this._activeIndex + 20);
      } else if (e.key === 'PageUp') {
        e.preventDefault();
        this.moveActiveTo(this._activeIndex - 20);
      } else if (e.key === ' ' || e.code === 'Space') {
        e.preventDefault();
        const activeRow = this._rows[this._activeIndex];
        if (activeRow) {
          this.toggleRowById(activeRow.id);
        }
      }
    });
  }

  private syncPool() {
    if (!this._viewportEl || !this._sliceEl) {
      return;
    }
    const {start, end} = computeVirtualSlice(
      this._rows.length,
      this._viewportEl.scrollTop,
      ROW_HEIGHT,
      POOL_SIZE,
    );
    this._sliceEl.style.transform = `translateY(${start * ROW_HEIGHT}px)`;

    const count = end - start;
    for (let i = 0; i < this._pool.length; i++) {
      const slot = this._pool[i];
      if (i >= count) {
        slot.root.hidden = true;
        slot.rowIndex = -1;
        slot.root.removeAttribute('data-lab-item');
        continue;
      }
      const idx = start + i;
      const row = this._rows[idx];
      const ticked = this._selectedIds.has(row.id);
      const active = idx === this._activeIndex;

      slot.root.hidden = false;
      slot.rowIndex = idx;
      slot.root.setAttribute('data-lab-item', row.id);
      slot.root.setAttribute('aria-selected', ticked ? 'true' : 'false');
      slot.root.className =
        'v-row' +
        (ticked ? ' is-ticked' : '') +
        (active ? ' is-active' : '');
      slot.checkbox.checked = ticked;
      slot.labelCell.textContent = row.label;
      slot.ownerCell.textContent = row.owner;
      slot.amountCell.textContent =
        '$' + row.amount.toLocaleString('en-US');
    }
  }
}

if (!customElements.get('desk-virtual-table')) {
  customElements.define('desk-virtual-table', DeskVirtualTable);
}
