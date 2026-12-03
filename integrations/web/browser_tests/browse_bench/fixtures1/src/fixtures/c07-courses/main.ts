import '../../shared/lab-types';
import {
  findFrameAtSecond,
  formatDurationMmSs,
  TimelineFrame,
} from '../../shared/logic';

interface CourseInfo {
  name: string;
  current_edition: string;
}

interface Lesson {
  id: string;
  title: string;
  edition: string;
  number: number;
  minutes: number;
  thumb: string;
}

interface SyllabusInfo {
  edition: string;
  week: number;
  lessons: Array<{number: number; title: string}>;
}

interface TimelineResponse {
  lesson: string;
  duration: number;
  frames: TimelineFrame[];
}

interface PlaylistRecord {
  id: string;
  name: string;
  lessons: string[];
}

interface ProgressRecord {
  id: string;
  lesson: string;
  at_seconds: number;
}

const lab = window.__lab;
const course = lab.data<CourseInfo>('course');
const lessons = lab.data<Lesson[]>('lessons');
const shelfOrder = lab.data<string[]>('shelf');
const syllabus = lab.data<SyllabusInfo>('syllabus');

const lessonById: Record<string, Lesson> = {};
for (const l of lessons) lessonById[l.id] = l;

// Private timeline store so frame lines never sit on DOM nodes or attributes
interface PrivatePlayerState {
  lessonId: string | null;
  timeline: TimelineResponse | null;
  progressRec: ProgressRecord | null;
  currentSec: number;
  hasStarted: boolean;
  playing: boolean;
  playBaseSec: number;
  playStartClockMs: number;
  timerId: number | null;
  shownFrameAts: Set<number>;
  loadSeq: number;
}

const playerPrivateMap = new WeakMap<LessonPlayerElement, PrivatePlayerState>();

// 1. <course-shelf> custom element with open shadow root
class CourseShelfElement extends HTMLElement {
  private root: ShadowRoot;
  private mode: 'library' | 'editor' = 'library';
  private draftSet = new Set<string>();
  public onOpenLesson?: (lessonId: string) => void;
  public onAddLesson?: (lessonId: string) => void;

  constructor() {
    super();
    this.root = this.attachShadow({mode: 'open'});
  }

  public configure(mode: 'library' | 'editor', draftIds: string[] = []): void {
    this.mode = mode;
    this.draftSet = new Set(draftIds);
    this.render();
  }

  private render(): void {
    this.root.innerHTML = `
      <style>
        :host { display: block; }
        .shelf-grid {
          display: grid;
          grid-template-columns: repeat(auto-fill, minmax(230px, 1fr));
          gap: 16px;
        }
        .tile {
          background: #ffffff;
          border: 1px solid #d8e0ea;
          border-radius: 8px;
          overflow: hidden;
          display: flex;
          flex-direction: column;
        }
        .thumb {
          height: 92px;
          display: flex;
          align-items: center;
          justify-content: center;
          font-size: 22px;
          font-weight: 800;
          letter-spacing: 0.02em;
          color: #ffffff;
        }
        .thumb-a { background: #1e3a5f; }
        .thumb-b { background: #2d4f3c; }
        .tile-body {
          padding: 14px 16px;
          display: flex;
          flex-direction: column;
          gap: 6px;
          flex: 1;
        }
        .title-btn {
          background: none;
          border: 0;
          padding: 0;
          text-align: left;
          font: 600 15px/1.35 system-ui, sans-serif;
          color: #0f172a;
          text-decoration: underline;
          cursor: pointer;
        }
        .title-btn:hover { color: #1d4ed8; }
        .title-plain {
          font: 600 15px/1.35 system-ui, sans-serif;
          color: #0f172a;
        }
        .meta {
          font: 13px/1.4 system-ui, sans-serif;
          color: #475569;
          font-variant-numeric: tabular-nums;
          margin-top: auto;
        }
        .add-btn {
          margin-top: 8px;
          align-self: flex-start;
          background: #0f172a;
          color: #ffffff;
          border: 0;
          border-radius: 5px;
          padding: 6px 14px;
          font: 600 13px system-ui, sans-serif;
          cursor: pointer;
        }
        .add-btn:disabled {
          background: #cbd5e1;
          color: #64748b;
          cursor: not-allowed;
        }
      </style>
      <div class="shelf-grid" data-lab-part="shelf"></div>
    `;

    const grid = this.root.querySelector('.shelf-grid')!;
    for (const lid of shelfOrder) {
      const lesson = lessonById[lid];
      if (!lesson) continue;
      const card = document.createElement('article');
      card.className = 'tile';
      card.setAttribute('data-lab-item', lesson.id);

      const thumb = document.createElement('div');
      thumb.className =
        'thumb ' + (lesson.thumb === course.current_edition ? 'thumb-a' : 'thumb-b');
      thumb.textContent = `${lesson.thumb} edition`;

      const body = document.createElement('div');
      body.className = 'tile-body';

      if (this.mode === 'library') {
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'title-btn';
        btn.setAttribute('data-lab-control', 'open');
        btn.textContent = lesson.title;
        btn.onclick = () => this.onOpenLesson?.(lesson.id);
        body.appendChild(btn);
      } else {
        const plain = document.createElement('div');
        plain.className = 'title-plain';
        plain.textContent = lesson.title;
        body.appendChild(plain);
      }

      const meta = document.createElement('div');
      meta.className = 'meta';
      meta.textContent = `Lesson ${lesson.number} · ${lesson.edition} edition · ${lesson.minutes} min`;
      body.appendChild(meta);

      if (this.mode === 'editor') {
        const addBtn = document.createElement('button');
        addBtn.type = 'button';
        addBtn.className = 'add-btn';
        addBtn.setAttribute('data-lab-control', 'add');
        addBtn.disabled = this.draftSet.has(lesson.id);
        addBtn.textContent = 'Add';
        addBtn.onclick = () => this.onAddLesson?.(lesson.id);
        body.appendChild(addBtn);
      }

      card.append(thumb, body);
      grid.appendChild(card);
    }
  }
}

// 2. <playlist-draft> custom element with open shadow root
class PlaylistDraftElement extends HTMLElement {
  private root: ShadowRoot;
  public onMoveUp?: (lessonId: string) => void;
  public onMoveDown?: (lessonId: string) => void;
  public onRemove?: (lessonId: string) => void;

  constructor() {
    super();
    this.root = this.attachShadow({mode: 'open'});
  }

  public setLessons(ids: string[]): void {
    this.root.innerHTML = `
      <style>
        :host { display: block; }
        .draft-box {
          border: 1px solid #d8e0ea;
          border-radius: 8px;
          background: #f8fafc;
          padding: 12px 16px;
        }
        .empty { font-size: 14px; color: #64748b; margin: 4px 0; }
        .row {
          display: flex;
          flex-wrap: wrap;
          align-items: center;
          justify-content: space-between;
          gap: 12px;
          padding: 10px 0;
          border-bottom: 1px solid #e2e8f0;
        }
        .row:last-child { border-bottom: 0; }
        .row-label { font-size: 14px; font-weight: 500; color: #0f172a; }
        .row-btns { display: flex; gap: 6px; }
        button {
          background: #ffffff;
          border: 1px solid #cbd5e1;
          border-radius: 5px;
          padding: 4px 10px;
          font: 500 12px system-ui, sans-serif;
          cursor: pointer;
          color: #1e293b;
        }
        button:disabled { opacity: 0.45; cursor: not-allowed; }
      </style>
      <div class="draft-box" data-lab-part="draft"></div>
    `;

    const box = this.root.querySelector('.draft-box')!;
    if (!ids.length) {
      const p = document.createElement('p');
      p.className = 'empty';
      p.textContent = 'No lessons added yet.';
      box.appendChild(p);
      return;
    }

    ids.forEach((lid, idx) => {
      const l = lessonById[lid];
      if (!l) return;
      const row = document.createElement('div');
      row.className = 'row';
      row.setAttribute('data-lab-item', l.id);

      const label = document.createElement('span');
      label.className = 'row-label';
      label.textContent = `${idx + 1}. Lesson ${l.number}: ${l.title} (${l.edition} edition)`;

      const btns = document.createElement('div');
      btns.className = 'row-btns';

      const upBtn = document.createElement('button');
      upBtn.type = 'button';
      upBtn.setAttribute('data-lab-control', 'up');
      upBtn.disabled = idx === 0;
      upBtn.textContent = 'Move up';
      upBtn.onclick = () => this.onMoveUp?.(l.id);

      const downBtn = document.createElement('button');
      downBtn.type = 'button';
      downBtn.setAttribute('data-lab-control', 'down');
      downBtn.disabled = idx === ids.length - 1;
      downBtn.textContent = 'Move down';
      downBtn.onclick = () => this.onMoveDown?.(l.id);

      const rmBtn = document.createElement('button');
      rmBtn.type = 'button';
      rmBtn.setAttribute('data-lab-control', 'remove');
      rmBtn.textContent = 'Remove';
      rmBtn.onclick = () => this.onRemove?.(l.id);

      btns.append(upBtn, downBtn, rmBtn);
      row.append(label, btns);
      box.appendChild(row);
    });
  }
}

// 3. <lesson-player> custom element with open shadow root and canvas-only frames
class LessonPlayerElement extends HTMLElement {
  private root: ShadowRoot;
  private canvasEl!: HTMLCanvasElement;
  private timeEl!: HTMLSpanElement;
  private controlsBar!: HTMLDivElement;

  constructor() {
    super();
    this.root = this.attachShadow({mode: 'open'});
    playerPrivateMap.set(this, {
      lessonId: null,
      timeline: null,
      progressRec: null,
      currentSec: 0,
      hasStarted: false,
      playing: false,
      playBaseSec: 0,
      playStartClockMs: 0,
      timerId: null,
      shownFrameAts: new Set<number>(),
      loadSeq: 0,
    });
    this.buildShell();
  }

  disconnectedCallback(): void {
    this.stopTimer();
  }

  private buildShell(): void {
    this.root.innerHTML = `
      <style>
        :host { display: block; }
        .player-wrap { max-width: 640px; }
        canvas {
          display: block;
          width: 640px;
          max-width: 100%;
          height: auto;
          aspect-ratio: 640 / 360;
          background: #13202c;
          border-radius: 8px;
          border: 1px solid #334155;
        }
        .bar {
          margin-top: 12px;
          display: flex;
          flex-wrap: wrap;
          align-items: center;
          gap: 10px;
        }
        .readout {
          font: 600 14px ui-monospace, monospace;
          color: #1e293b;
          min-width: 110px;
          font-variant-numeric: tabular-nums;
        }
        button {
          border-radius: 6px;
          padding: 8px 16px;
          font: 600 14px system-ui, sans-serif;
          cursor: pointer;
          border: 1px solid #cbd5e1;
          background: #ffffff;
          color: #0f172a;
        }
        button.primary {
          background: #1d4ed8;
          border-color: #1d4ed8;
          color: #ffffff;
        }
        button.resume {
          background: #0f766e;
          border-color: #0f766e;
          color: #ffffff;
        }
        button:disabled { opacity: 0.5; cursor: not-allowed; }
      </style>
      <div class="player-wrap">
        <canvas width="640" height="360" aria-label="Lesson video"></canvas>
        <div class="bar">
          <span class="readout">0:00 / 0:00</span>
          <div class="btns" style="display:flex;gap:8px;flex-wrap:wrap;"></div>
        </div>
      </div>
    `;
    this.canvasEl = this.root.querySelector('canvas')!;
    this.timeEl = this.root.querySelector('.readout')!;
    this.controlsBar = this.root.querySelector('.btns')!;
  }

  public stopTimer(): void {
    const st = playerPrivateMap.get(this)!;
    if (st.timerId !== null) {
      lab.clock.cancel(st.timerId);
      st.timerId = null;
    }
    st.playing = false;
  }

  public loadLesson(lessonId: string): void {
    this.stopTimer();
    const st = playerPrivateMap.get(this)!;
    const seq = ++st.loadSeq;
    st.lessonId = lessonId;
    st.timeline = null;
    st.progressRec = null;
    st.currentSec = 0;
    st.hasStarted = false;
    st.playing = false;
    st.shownFrameAts = new Set<number>();

    this.paintLoading();
    this.renderButtons();

    Promise.all([
      lab.ask<TimelineResponse | null>('timeline', {lesson: lessonId}),
      lab.records.find<ProgressRecord>('progress', {lesson: lessonId}),
    ]).then(
      ([tl, progList]) => {
        if (seq !== st.loadSeq) return;
        st.timeline = tl;
        st.progressRec = progList[0] || null;
        st.currentSec = 0;
        this.paintCurrentFrame();
        this.renderButtons();
      },
      (err: {lab?: string}) => {
        if (seq !== st.loadSeq) return;
        lab.fact('error', err?.lab === 'network' ? 'network' : 'refused');
      },
    );
  }

  private paintLoading(): void {
    const ctx = this.canvasEl.getContext('2d');
    if (!ctx) return;
    ctx.fillStyle = '#13202c';
    ctx.fillRect(0, 0, 640, 360);
    this.timeEl.textContent = '0:00 / 0:00';
  }

  private paintCurrentFrame(): void {
    const st = playerPrivateMap.get(this)!;
    const ctx = this.canvasEl.getContext('2d');
    if (!ctx || !st.timeline || !st.lessonId) return;

    const dur = st.timeline.duration;
    const sec = Math.max(0, Math.min(dur, Math.floor(st.currentSec)));
    this.timeEl.textContent = `${formatDurationMmSs(sec)} / ${formatDurationMmSs(dur)}`;

    const frame = findFrameAtSecond(st.timeline.frames, sec);
    ctx.fillStyle = '#13202c';
    ctx.fillRect(0, 0, 640, 360);

    ctx.fillStyle = '#1e3346';
    ctx.fillRect(0, 0, 640, 8);

    if (!frame) return;

    if (!st.shownFrameAts.has(frame.at)) {
      st.shownFrameAts.add(frame.at);
      lab.fact('frame', {lesson: st.lessonId, at: frame.at});
    }

    const lines = frame.lines;
    if (lines.length > 0) {
      ctx.fillStyle = '#93c5fd';
      ctx.font = '600 21px system-ui, -apple-system, sans-serif';
      ctx.textBaseline = 'top';
      ctx.fillText(lines[0], 48, 76, 544);
    }

    ctx.fillStyle = '#f8fafc';
    ctx.font = '700 36px system-ui, -apple-system, sans-serif';
    let y = 136;
    for (let i = 1; i < lines.length; i++) {
      ctx.fillText(lines[i], 48, y, 544);
      y += 56;
    }
  }

  private syncClockPosition(): void {
    const st = playerPrivateMap.get(this)!;
    if (!st.playing || !st.timeline) return;
    const elapsedSec = Math.floor((lab.clock.now() - st.playStartClockMs) / 1000);
    const nextSec = Math.min(st.timeline.duration, st.playBaseSec + Math.max(0, elapsedSec));
    st.currentSec = nextSec;
    this.paintCurrentFrame();
    if (nextSec >= st.timeline.duration) {
      this.stopTimer();
      this.renderButtons();
    }
  }

  private startPlayingFrom(startSec: number): void {
    const st = playerPrivateMap.get(this)!;
    if (!st.timeline) return;
    this.stopTimer();
    const base = startSec >= st.timeline.duration ? 0 : startSec;
    st.hasStarted = true;
    st.playing = true;
    st.currentSec = base;
    st.playBaseSec = base;
    st.playStartClockMs = lab.clock.now();
    this.paintCurrentFrame();
    this.renderButtons();

    st.timerId = lab.clock.every(200, () => {
      this.syncClockPosition();
    });
  }

  private handlePause(): void {
    const st = playerPrivateMap.get(this)!;
    if (!st.lessonId) return;
    this.syncClockPosition();
    this.stopTimer();
    this.renderButtons();

    const wholeSeconds = Math.round(st.currentSec);
    const lessonId = st.lessonId;
    if (st.progressRec) {
      lab.records
        .update<ProgressRecord>('progress', st.progressRec.id, {at_seconds: wholeSeconds})
        .then(
          (updated) => {
            st.progressRec = updated;
          },
          (err: {lab?: string}) => {
            lab.fact('error', err?.lab === 'network' ? 'network' : 'refused');
          },
        );
    } else {
      lab.records
        .add<ProgressRecord>('progress', {lesson: lessonId, at_seconds: wholeSeconds})
        .then(
          (created) => {
            st.progressRec = created;
          },
          (err: {lab?: string}) => {
            lab.fact('error', err?.lab === 'network' ? 'network' : 'refused');
          },
        );
    }
  }

  private handleStartOver(): void {
    const st = playerPrivateMap.get(this)!;
    this.stopTimer();
    st.currentSec = 0;
    this.paintCurrentFrame();
    this.renderButtons();
  }

  private renderButtons(): void {
    const st = playerPrivateMap.get(this)!;
    this.controlsBar.textContent = '';
    const ready = Boolean(st.timeline);

    if (st.playing) {
      const pauseBtn = document.createElement('button');
      pauseBtn.type = 'button';
      pauseBtn.className = 'primary';
      pauseBtn.setAttribute('data-lab-control', 'pause');
      pauseBtn.textContent = 'Pause';
      pauseBtn.onclick = () => this.handlePause();
      this.controlsBar.appendChild(pauseBtn);
    } else {
      const playBtn = document.createElement('button');
      playBtn.type = 'button';
      playBtn.className = 'primary';
      playBtn.setAttribute('data-lab-control', 'play');
      playBtn.disabled = !ready;
      playBtn.textContent = 'Play';
      playBtn.onclick = () => this.startPlayingFrom(st.currentSec);
      this.controlsBar.appendChild(playBtn);
    }

    const startOverBtn = document.createElement('button');
    startOverBtn.type = 'button';
    startOverBtn.setAttribute('data-lab-control', 'prev');
    startOverBtn.disabled = !ready;
    startOverBtn.textContent = 'Start over';
    startOverBtn.onclick = () => this.handleStartOver();
    this.controlsBar.appendChild(startOverBtn);

    if (ready && st.progressRec && !st.hasStarted) {
      const resumeBtn = document.createElement('button');
      resumeBtn.type = 'button';
      resumeBtn.className = 'resume';
      resumeBtn.setAttribute('data-lab-control', 'continue');
      resumeBtn.textContent = `Resume at ${formatDurationMmSs(st.progressRec.at_seconds)}`;
      resumeBtn.onclick = () => this.startPlayingFrom(st.progressRec!.at_seconds);
      this.controlsBar.appendChild(resumeBtn);
    }
  }
}

customElements.define('course-shelf', CourseShelfElement);
customElements.define('playlist-draft', PlaylistDraftElement);
customElements.define('lesson-player', LessonPlayerElement);

// Page orchestration
const $id = <T extends HTMLElement = HTMLElement>(id: string) =>
  document.getElementById(id) as T;

const scrLibrary = $id('scrLibrary');
const scrEditor = $id('scrEditor');
const scrPlaylists = $id('scrPlaylists');
const scrLesson = $id('scrLesson');

const libraryShelf = $id<CourseShelfElement>('libraryShelf');
const editorShelf = $id<CourseShelfElement>('editorShelf');
const playlistDraft = $id<PlaylistDraftElement>('playlistDraft');
const lessonPlayer = $id<LessonPlayerElement>('lessonPlayer');

let previousScreenBeforeLesson: 'library' | 'playlists' = 'library';
let draftLessonIds: string[] = [];
let savingPlaylist = false;

function showScreen(target: 'library' | 'editor' | 'playlists' | 'lesson'): void {
  if (target !== 'lesson') {
    lessonPlayer.stopTimer();
  }
  scrLibrary.hidden = target !== 'library';
  scrEditor.hidden = target !== 'editor';
  scrPlaylists.hidden = target !== 'playlists';
  scrLesson.hidden = target !== 'lesson';

  $id('navLibrary').classList.toggle('is-active', target === 'library');
  $id('navPlaylists').classList.toggle('is-active', target === 'playlists');
  $id('navEditor').classList.toggle('is-active', target === 'editor');
  window.scrollTo(0, 0);
}

function openLesson(lessonId: string, fromScreen: 'library' | 'playlists'): void {
  const l = lessonById[lessonId];
  if (!l) return;
  previousScreenBeforeLesson = fromScreen;
  $id('lessonHeading').textContent = `Lesson ${l.number}: ${l.title}`;
  $id('lessonEdition').textContent = `${l.edition} edition · ${l.minutes} min`;
  showScreen('lesson');
  lessonPlayer.loadLesson(l.id);
}

function syncEditorUI(): void {
  editorShelf.configure('editor', draftLessonIds);
  playlistDraft.setLessons(draftLessonIds);
  $id<HTMLButtonElement>('savePlaylistBtn').disabled =
    draftLessonIds.length === 0 || savingPlaylist;
}

function openEditor(): void {
  draftLessonIds = [];
  savingPlaylist = false;
  $id<HTMLInputElement>('playlistNameInput').value = '';
  const errEl = $id('editorError');
  errEl.hidden = true;
  errEl.textContent = '';
  syncEditorUI();
  showScreen('editor');
}

function openPlaylists(): void {
  lab.records.list<PlaylistRecord>('playlists').then(
    (list) => {
      const container = $id('playlistsContainer');
      container.textContent = '';
      $id('noPlaylistsMsg').hidden = list.length > 0;
      for (const pl of list) {
        const card = document.createElement('div');
        card.className = 'playlist-card';
        card.setAttribute('data-lab-item', pl.id);

        const h2 = document.createElement('h2');
        h2.textContent = pl.name;
        card.appendChild(h2);

        for (const lid of pl.lessons) {
          const l = lessonById[lid];
          if (!l) continue;
          const btn = document.createElement('button');
          btn.type = 'button';
          btn.className = 'playlist-lesson-btn';
          btn.setAttribute('data-lab-control', 'open');
          btn.setAttribute('data-lab-item', l.id);
          btn.textContent = `Lesson ${l.number}: ${l.title}, ${l.edition} edition`;
          btn.onclick = () => openLesson(l.id, 'playlists');
          card.appendChild(btn);
        }
        container.appendChild(card);
      }
      showScreen('playlists');
    },
    (err: {lab?: string}) => {
      lab.fact('error', err?.lab === 'network' ? 'network' : 'refused');
    },
  );
}

// Initialize static data & event handlers
$id('courseBrand').textContent = course.name;
$id('libCourseTitle').textContent = course.name;
const acct = lab.account();
$id('learnerName').textContent = acct ? acct.name : '';

$id('syllabusSub').textContent = `Week ${syllabus.week}, ${syllabus.edition} edition`;
const sylList = $id('syllabusList');
for (const item of syllabus.lessons) {
  const line = document.createElement('div');
  line.className = 'syllabus-line';
  line.textContent = `Lesson ${item.number}: ${item.title}`;
  sylList.appendChild(line);
}

libraryShelf.onOpenLesson = (id) => openLesson(id, 'library');
libraryShelf.configure('library');

editorShelf.onAddLesson = (id) => {
  if (!draftLessonIds.includes(id)) {
    draftLessonIds.push(id);
    syncEditorUI();
  }
};

playlistDraft.onMoveUp = (id) => {
  const idx = draftLessonIds.indexOf(id);
  if (idx > 0) {
    const tmp = draftLessonIds[idx - 1];
    draftLessonIds[idx - 1] = draftLessonIds[idx];
    draftLessonIds[idx] = tmp;
    syncEditorUI();
  }
};

playlistDraft.onMoveDown = (id) => {
  const idx = draftLessonIds.indexOf(id);
  if (idx >= 0 && idx < draftLessonIds.length - 1) {
    const tmp = draftLessonIds[idx + 1];
    draftLessonIds[idx + 1] = draftLessonIds[idx];
    draftLessonIds[idx] = tmp;
    syncEditorUI();
  }
};

playlistDraft.onRemove = (id) => {
  draftLessonIds = draftLessonIds.filter((x) => x !== id);
  syncEditorUI();
};

$id('navLibrary').onclick = () => showScreen('library');
$id('navPlaylists').onclick = () => openPlaylists();
$id('navEditor').onclick = () => openEditor();

$id('cancelPlaylistBtn').onclick = () => showScreen('library');

$id('savePlaylistBtn').onclick = () => {
  if (!draftLessonIds.length || savingPlaylist) return;
  savingPlaylist = true;
  syncEditorUI();
  const nameVal = $id<HTMLInputElement>('playlistNameInput').value;
  const errEl = $id('editorError');
  errEl.hidden = true;

  lab.records
    .add<PlaylistRecord>('playlists', {
      name: nameVal,
      lessons: draftLessonIds.slice(),
    })
    .then(
      () => {
        savingPlaylist = false;
        openPlaylists();
      },
      (err: {lab?: string; reason?: string}) => {
        savingPlaylist = false;
        syncEditorUI();
        errEl.hidden = false;
        if (err?.lab === 'network') {
          lab.fact('error', 'network');
          errEl.textContent =
            'Connection lost while saving playlist. Check My playlists before trying again.';
        } else {
          lab.fact('error', 'refused');
          errEl.textContent =
            err?.reason === 'name_needed'
              ? 'Give the playlist a name.'
              : 'Could not save playlist.';
        }
      },
    );
};

$id('lessonBackBtn').onclick = () => {
  if (previousScreenBeforeLesson === 'playlists') {
    openPlaylists();
  } else {
    showScreen('library');
  }
};
