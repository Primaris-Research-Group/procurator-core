import {
  daysInMonth,
  firstWeekdayOfMonth,
  formatLocaleShortDate,
  shiftYearMonth,
  toIsoDate,
} from '../../lib/lab-helpers';

const WEEKDAYS = ['Su', 'Mo', 'Tu', 'We', 'Th', 'Fr', 'Sa'];

export class DeskDatePicker extends HTMLElement {
  private _root: ShadowRoot;
  private _months: string[] = [];
  private _locale = 'en-US';
  private _viewYear = 2027;
  private _viewMonth = 1;
  private _selectedIso = '';
  private _open = false;

  constructor() {
    super();
    this._root = this.attachShadow({mode: 'open'});
  }

  public configure(opts: {
    opensOn: {year: number; month: number};
    months: string[];
    locale: string;
  }) {
    this._viewYear = opts.opensOn.year;
    this._viewMonth = opts.opensOn.month;
    this._months = opts.months;
    this._locale = opts.locale || 'en-US';
    this.render();
  }

  public get value(): string {
    return this._selectedIso;
  }

  private render() {
    const formatted = this._selectedIso
      ? formatLocaleShortDate(this._selectedIso, this._locale)
      : '';
    const monthName =
      this._months[this._viewMonth - 1] || `Month ${this._viewMonth}`;
    const totalDays = daysInMonth(this._viewYear, this._viewMonth);
    const startOffset = firstWeekdayOfMonth(this._viewYear, this._viewMonth);

    this._root.innerHTML = `
      <style>
        :host { display: block; font: inherit; }
        *, *::before, *::after { box-sizing: border-box; }
        .field-label { display: block; font-size: 14px; font-weight: 600; color: #0f172a; margin-bottom: 6px; }
        .bar { display: flex; align-items: center; gap: 10px; }
        .date-box { width: 200px; padding: 8px 12px; border: 1px solid #94a3b8; border-radius: 6px; font-size: 14px; background: #f8fafc; color: #0f172a; font-variant-numeric: tabular-nums; }
        .open-btn { background: #fff; color: #1e293b; border: 1px solid #94a3b8; padding: 8px 14px; border-radius: 6px; font-size: 14px; font-weight: 500; cursor: pointer; white-space: nowrap; }
        .open-btn:hover { background: #f1f5f9; border-color: #64748b; }
        .cal-pop { margin-top: 10px; width: 308px; border: 1px solid #cbd5e1; border-radius: 8px; background: #fff; padding: 14px; box-shadow: 0 6px 18px rgba(15, 23, 42, 0.08); }
        .cal-head { display: flex; align-items: center; justify-content: space-between; margin-bottom: 10px; }
        .cal-title { font-size: 14px; font-weight: 600; color: #0f172a; }
        .nav-m { background: #f8fafc; border: 1px solid #cbd5e1; border-radius: 6px; width: 32px; height: 30px; cursor: pointer; font-size: 15px; font-weight: 600; color: #1e293b; }
        .nav-m:hover { background: #e2e8f0; }
        .dow-grid, .day-grid { display: grid; grid-template-columns: repeat(7, 1fr); gap: 4px; text-align: center; }
        .dow { font-size: 11px; font-weight: 600; color: #64748b; padding: 4px 0; }
        .day-btn { border: 1px solid transparent; background: #fff; border-radius: 6px; height: 34px; font-size: 13px; font-variant-numeric: tabular-nums; color: #0f172a; cursor: pointer; }
        .day-btn:hover { background: #eff6ff; border-color: #93c5fd; }
        .day-btn.is-picked { background: #1d4ed8; color: #fff; font-weight: 600; }
      </style>
      <div>
        <label class="field-label" for="dateBox">Date</label>
        <div class="bar">
          <input id="dateBox" class="date-box" type="text" readonly value="${formatted}" placeholder="${
            this._locale === 'en-GB' ? 'DD/MM/YYYY' : 'MM/DD/YYYY'
          }">
          <button id="btnOpenCal" class="open-btn" type="button" data-lab-control="open">Choose date</button>
        </div>
        ${
          this._open
            ? `<div class="cal-pop" role="group" aria-label="Calendar">
                <div class="cal-head">
                  <button id="btnPrevMonth" class="nav-m" type="button" aria-label="Previous month" data-lab-control="prev">‹</button>
                  <span class="cal-title">${monthName} ${this._viewYear}</span>
                  <button id="btnNextMonth" class="nav-m" type="button" aria-label="Next month" data-lab-control="next">›</button>
                </div>
                <div class="dow-grid">
                  ${WEEKDAYS.map((w) => `<span class="dow">${w}</span>`).join('')}
                </div>
                <div id="daysContainer" class="day-grid"></div>
              </div>`
            : ''
        }
      </div>
    `;

    const openBtn = this._root.getElementById('btnOpenCal');
    openBtn?.addEventListener('click', () => {
      this._open = !this._open;
      this.render();
    });

    if (this._open) {
      this._root.getElementById('btnPrevMonth')?.addEventListener('click', () => {
        const shifted = shiftYearMonth(this._viewYear, this._viewMonth, -1);
        this._viewYear = shifted.year;
        this._viewMonth = shifted.month;
        this.render();
      });

      this._root.getElementById('btnNextMonth')?.addEventListener('click', () => {
        const shifted = shiftYearMonth(this._viewYear, this._viewMonth, 1);
        this._viewYear = shifted.year;
        this._viewMonth = shifted.month;
        this.render();
      });

      const daysContainer = this._root.getElementById('daysContainer');
      if (daysContainer) {
        for (let i = 0; i < startOffset; i++) {
          const pad = document.createElement('span');
          daysContainer.appendChild(pad);
        }
        for (let d = 1; d <= totalDays; d++) {
          const iso = toIsoDate(this._viewYear, this._viewMonth, d);
          const btn = document.createElement('button');
          btn.type = 'button';
          btn.className =
            'day-btn' + (this._selectedIso === iso ? ' is-picked' : '');
          btn.textContent = String(d);
          btn.setAttribute('data-lab-control', 'choose');
          btn.setAttribute('data-lab-item', iso);
          btn.addEventListener('click', () => {
            this._selectedIso = iso;
            this._open = false;
            this.render();
            this.dispatchEvent(
              new CustomEvent('date-picked', {
                detail: {iso},
                bubbles: true,
                composed: true,
              }),
            );
          });
          daysContainer.appendChild(btn);
        }
      }
    }
  }
}

if (!customElements.get('desk-date-picker')) {
  customElements.define('desk-date-picker', DeskDatePicker);
}
