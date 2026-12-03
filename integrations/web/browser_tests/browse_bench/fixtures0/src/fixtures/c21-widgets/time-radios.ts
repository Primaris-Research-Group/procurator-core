export interface TimeSlotOption {
  id: string;
  label: string;
}

export class DeskTimeRadios extends HTMLElement {
  private _root: ShadowRoot;
  private _slots: TimeSlotOption[] = [];
  private _chosen: TimeSlotOption | null = null;

  constructor() {
    super();
    this._root = this.attachShadow({mode: 'open'});
    this.render();
  }

  public setSlots(slots: TimeSlotOption[]) {
    this._slots = slots;
    if (
      this._chosen &&
      !slots.some((s) => s.id === this._chosen?.id)
    ) {
      this._chosen = null;
    }
    this.render();
  }

  public get chosen(): TimeSlotOption | null {
    return this._chosen;
  }

  private pickSlot(slot: TimeSlotOption) {
    this._chosen = slot;
    this.render();
    this.dispatchEvent(
      new CustomEvent('slot-picked', {
        detail: {slot},
        bubbles: true,
        composed: true,
      }),
    );
  }

  private render() {
    this._root.innerHTML = `
      <style>
        :host { display: block; font: inherit; }
        *, *::before, *::after { box-sizing: border-box; }
        .group-title { font-size: 14px; font-weight: 600; color: #0f172a; margin-bottom: 8px; }
        .hint { font-size: 13px; color: #64748b; }
        .radios { display: flex; flex-wrap: wrap; gap: 8px; }
        .radio-chip { display: inline-flex; align-items: center; gap: 8px; padding: 8px 14px; border: 1px solid #94a3b8; border-radius: 6px; background: #fff; color: #0f172a; font-size: 14px; font-variant-numeric: tabular-nums; cursor: pointer; user-select: none; }
        .radio-chip:hover { border-color: #2563eb; background: #eff6ff; }
        .radio-chip.is-on { background: #1d4ed8; border-color: #1d4ed8; color: #fff; font-weight: 600; }
        .radio-chip:focus-visible { outline: 2px solid #1d4ed8; outline-offset: 2px; }
        .dot { width: 12px; height: 12px; border-radius: 50%; border: 1.5px solid currentColor; display: inline-flex; align-items: center; justify-content: center; }
        .dot-fill { width: 6px; height: 6px; border-radius: 50%; background: currentColor; }
      </style>
      <div>
        <div class="group-title">Time</div>
        ${
          this._slots.length === 0
            ? `<div class="hint">Choose a date and branch to see available times.</div>`
            : `<div id="radioList" class="radios" role="radiogroup" aria-label="Time"></div>`
        }
      </div>
    `;

    const listEl = this._root.getElementById('radioList');
    if (!listEl) {
      return;
    }

    for (const slot of this._slots) {
      const checked = Boolean(this._chosen && this._chosen.id === slot.id);
      const chip = document.createElement('div');
      chip.setAttribute('role', 'radio');
      chip.setAttribute('aria-checked', checked ? 'true' : 'false');
      chip.setAttribute('tabindex', '0');
      chip.setAttribute('data-lab-control', 'choose');
      chip.setAttribute('data-lab-item', slot.id);
      chip.className = 'radio-chip' + (checked ? ' is-on' : '');

      const dot = document.createElement('span');
      dot.className = 'dot';
      dot.setAttribute('aria-hidden', 'true');
      if (checked) {
        const inner = document.createElement('span');
        inner.className = 'dot-fill';
        dot.appendChild(inner);
      }

      const txt = document.createElement('span');
      txt.textContent = slot.label;

      chip.appendChild(dot);
      chip.appendChild(txt);

      chip.addEventListener('click', () => {
        this.pickSlot(slot);
      });
      chip.addEventListener('keydown', (e: KeyboardEvent) => {
        if (e.key === ' ' || e.key === 'Enter') {
          e.preventDefault();
          this.pickSlot(slot);
        }
      });

      listEl.appendChild(chip);
    }
  }
}

if (!customElements.get('desk-time-radios')) {
  customElements.define('desk-time-radios', DeskTimeRadios);
}
