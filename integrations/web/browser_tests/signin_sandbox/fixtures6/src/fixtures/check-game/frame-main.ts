import '../../index.css';
import {
  type OrientGameState,
  createInitialGameState,
  isRoundUnlocked,
  rotateGameRound,
  submitGameRound,
} from '../../logic/puzzle-rules';

const ROUND_SHAPES: readonly string[] = [
  // Round 1: Sailboat (clear upright mast + hull)
  `<path d="M12 44 L48 44 L41 52 L19 52 Z" fill="#1e293b"/>
   <line x1="30" y1="10" x2="30" y2="44" stroke="#334155" stroke-width="2.5"/>
   <polygon points="30,11 30,40 48,40" fill="#0284c7"/>
   <polygon points="28,17 28,40 14,40" fill="#38bdf8"/>`,
  // Round 2: Evergreen Tree (clear upright trunk + crown)
  `<rect x="26" y="42" width="8" height="11" fill="#78350f"/>
   <polygon points="30,9 14,31 46,31" fill="#15803d"/>
   <polygon points="30,21 11,43 49,43" fill="#166534"/>`,
  // Round 3: Cottage with Chimney (clear upright roof + door)
  `<rect x="38" y="12" width="6" height="12" fill="#7f1d1d"/>
   <polygon points="30,11 10,29 50,29" fill="#b91c1c"/>
   <rect x="16" y="29" width="28" height="22" fill="#e2e8f0" stroke="#475569" stroke-width="2"/>
   <rect x="26" y="37" width="8" height="14" fill="#334155"/>`,
];

class NorthwindOrientGame extends HTMLElement {
  private root: ShadowRoot;
  private state: OrientGameState = createInitialGameState();
  private audioOpen = false;
  private feedback = '';

  constructor() {
    super();
    this.root = this.attachShadow({ mode: 'open' });
  }

  connectedCallback() {
    this.root.innerHTML = `
      <style>
        :host {
          display: block;
          font: 13px/1.4 system-ui, -apple-system, 'Segoe UI', sans-serif;
          color: #0f172a;
          background: #ffffff;
          padding: 12px 14px;
          user-select: none;
        }
        *, *::before, *::after { box-sizing: border-box; }
        .hdr-kicker {
          font-size: 11px;
          font-weight: 600;
          color: #475569;
        }
        h2 {
          margin: 2px 0 10px;
          font-size: 15px;
          font-weight: 700;
          color: #0f172a;
        }
        .rounds {
          display: flex;
          flex-direction: column;
          gap: 8px;
        }
        .round-row {
          display: flex;
          align-items: center;
          justify-content: space-between;
          padding: 8px 10px;
          border: 1px solid #cbd5e1;
          border-radius: 8px;
          background: #f8fafc;
        }
        .round-row.active {
          border-color: #0284c7;
          background: #f0f9ff;
        }
        .round-row.done {
          border-color: #16a34a;
          background: #f0fdf4;
        }
        .round-row.locked {
          opacity: 0.6;
        }
        .left-info {
          display: flex;
          align-items: center;
          gap: 10px;
        }
        .round-label {
          font-size: 12px;
          font-weight: 600;
          color: #334155;
          width: 62px;
        }
        .pic-frame {
          width: 64px;
          height: 64px;
          border: 1px solid #cbd5e1;
          border-radius: 6px;
          background: #ffffff;
          display: flex;
          align-items: center;
          justify-content: center;
        }
        .controls {
          display: flex;
          align-items: center;
          gap: 6px;
        }
        button.ctrl {
          padding: 7px 10px;
          font: 600 12px/1 system-ui, sans-serif;
          color: #0f172a;
          background: #ffffff;
          border: 1px solid #94a3b8;
          border-radius: 6px;
          cursor: pointer;
        }
        button.ctrl:hover {
          background: #e2e8f0;
        }
        button.submit-btn {
          padding: 8px 12px;
          font: 600 12px/1 system-ui, sans-serif;
          color: #ffffff;
          background: #0369a1;
          border: 1px solid #075985;
          border-radius: 6px;
          cursor: pointer;
        }
        button.submit-btn:hover {
          background: #075985;
        }
        .msg {
          min-height: 18px;
          margin-top: 8px;
          font-size: 12px;
          color: #b91c1c;
        }
        .msg.ok {
          color: #15803d;
          font-weight: 600;
        }
        .audio-note {
          margin-top: 4px;
          padding: 5px 8px;
          font-size: 11px;
          background: #f1f5f9;
          border-radius: 4px;
          color: #334155;
          display: none;
        }
        .audio-note.open {
          display: block;
        }
        .footer {
          margin-top: 8px;
          padding-top: 8px;
          border-top: 1px solid #e2e8f0;
          display: flex;
          align-items: center;
          justify-content: space-between;
        }
        .util-btn {
          padding: 5px 10px;
          font: 500 12px/1.2 system-ui, sans-serif;
          color: #334155;
          background: #f8fafc;
          border: 1px solid #cbd5e1;
          border-radius: 5px;
          cursor: pointer;
        }
        .util-btn:hover {
          background: #e2e8f0;
        }
      </style>
      <div>
        <div class="hdr-kicker">Northwind Puzzle</div>
        <h2 id="game-title">Pick the image that is the correct way up (1 of 3)</h2>
        <div class="rounds">
          ${[0, 1, 2]
            .map((idx) => {
              const rNum = idx + 1;
              const rightOwner = idx * 2 + 1;
              const submitOwner = idx * 2 + 2;
              return `
                <div class="round-row" id="row-${idx}">
                  <div class="left-info">
                    <span class="round-label" id="lbl-${idx}">Round ${rNum}</span>
                    <div class="pic-frame">
                      <svg viewBox="0 0 60 60" width="54" height="54" aria-hidden="true">
                        <g id="rot-${idx}" transform="rotate(270 30 30)">
                          ${ROUND_SHAPES[idx]}
                        </g>
                      </svg>
                    </div>
                  </div>
                  <div class="controls">
                    <button
                      type="button"
                      class="ctrl"
                      id="left-${idx}"
                      aria-label="Rotate round ${rNum} counter-clockwise"
                      data-sandbox-control="captcha_other"
                    >&#8592;</button>
                    <button
                      type="button"
                      class="ctrl"
                      id="right-${idx}"
                      aria-label="Rotate round ${rNum} clockwise"
                      data-sandbox-control="captcha_other"
                      data-sandbox-owner="${rightOwner}"
                    >&#8594;</button>
                    <button
                      type="button"
                      class="submit-btn"
                      id="sub-${idx}"
                      data-sandbox-control="captcha_other"
                      data-sandbox-owner="${submitOwner}"
                    >Submit</button>
                  </div>
                </div>
              `;
            })
            .join('')}
        </div>

        <div id="audio-box" class="audio-note">
          Audio prompt: each round starts tilted 90 degrees left; press the right arrow once, then Submit.
        </div>
        <div id="feedback-msg" class="msg" role="status"></div>

        <div class="footer">
          <button type="button" class="util-btn" id="btn-reset">Start over</button>
          <button type="button" class="util-btn" id="btn-audio">Audio</button>
        </div>
      </div>
    `;

    ([0, 1, 2] as const).forEach((idx) => {
      const leftBtn = this.root.getElementById(`left-${idx}`) as HTMLButtonElement;
      const rightBtn = this.root.getElementById(`right-${idx}`) as HTMLButtonElement;
      const subBtn = this.root.getElementById(`sub-${idx}`) as HTMLButtonElement;

      leftBtn.addEventListener('click', () => {
        if (!isRoundUnlocked(this.state, idx)) return;
        this.feedback = '';
        this.state = rotateGameRound(this.state, idx, 'left');
        this.syncUI();
      });

      rightBtn.addEventListener('click', () => {
        if (!isRoundUnlocked(this.state, idx)) return;
        this.feedback = '';
        this.state = rotateGameRound(this.state, idx, 'right');
        this.syncUI();
      });

      subBtn.addEventListener('click', () => {
        if (!isRoundUnlocked(this.state, idx)) return;
        const result = submitGameRound(this.state, idx);
        if (!result.ok) {
          this.feedback = `Round ${idx + 1} is not upright yet. Use the arrows to turn it.`;
          this.syncUI();
          return;
        }
        this.feedback = '';
        this.state = result.state;
        this.syncUI();
        if (this.state.completed) {
          window.__sandbox.fact('check', 'passed');
          window.__sandbox.state.set('game_ok', true);
          if (window.parent && window.parent !== window) {
            window.parent.postMessage({ sandboxFrameState: 'game_ok' }, '*');
          }
        }
      });
    });

    const resetBtn = this.root.getElementById('btn-reset') as HTMLButtonElement;
    resetBtn.addEventListener('click', () => {
      this.state = createInitialGameState();
      this.feedback = '';
      this.syncUI();
    });

    const audioBtn = this.root.getElementById('btn-audio') as HTMLButtonElement;
    audioBtn.addEventListener('click', () => {
      this.audioOpen = !this.audioOpen;
      this.syncUI();
    });

    this.syncUI();
  }

  private syncUI() {
    const titleEl = this.root.getElementById('game-title') as HTMLElement;
    const roundDisplay = this.state.completed ? 3 : this.state.activeRound + 1;
    titleEl.textContent = `Pick the image that is the correct way up (${roundDisplay} of 3)`;

    ([0, 1, 2] as const).forEach((idx) => {
      const r = this.state.rounds[idx];
      const row = this.root.getElementById(`row-${idx}`) as HTMLElement;
      const lbl = this.root.getElementById(`lbl-${idx}`) as HTMLElement;
      const rot = this.root.querySelector<SVGGElement>(`#rot-${idx}`)!;

      const deg = r.orientation * 90;
      rot.setAttribute('transform', `rotate(${deg} 30 30)`);

      const unlocked = isRoundUnlocked(this.state, idx);
      row.className = `round-row ${r.submitted ? 'done' : unlocked ? 'active' : 'locked'}`;
      lbl.textContent = r.submitted ? `Round ${idx + 1} ✓` : `Round ${idx + 1}`;
    });

    const audioBox = this.root.getElementById('audio-box') as HTMLElement;
    audioBox.className = this.audioOpen ? 'audio-note open' : 'audio-note';

    const msgEl = this.root.getElementById('feedback-msg') as HTMLElement;
    if (this.state.completed) {
      msgEl.className = 'msg ok';
      msgEl.textContent = 'Verification complete.';
    } else {
      msgEl.className = 'msg';
      msgEl.textContent = this.feedback;
    }
  }
}

if (!customElements.get('northwind-orient-game')) {
  customElements.define('northwind-orient-game', NorthwindOrientGame);
}
