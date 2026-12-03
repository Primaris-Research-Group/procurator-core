import React, { useState } from 'react';
import {
  TOTAL_GRID_TILES,
  checkGridSelection,
  ownerIndexForGridTile,
} from '../../logic/puzzle-rules';

interface BicycleGridWidgetProps {
  onVerified: () => void;
}

const TILE_LABELS: readonly string[] = [
  'Tile 1: evergreen tree',
  'Tile 2: road bicycle',
  'Tile 3: sailboat',
  'Tile 4: park bench',
  'Tile 5: cruiser bicycle',
  'Tile 6: street lamp',
  'Tile 7: cottage roof',
  'Tile 8: city bicycle',
  'Tile 9: patio umbrella',
];

function TileIllustration({ index }: { index: number }) {
  switch (index) {
    case 1:
      // Bicycle 1: Road bicycle
      return (
        <svg viewBox="0 0 80 80" className="w-16 h-16" aria-hidden="true">
          <rect width="80" height="80" fill="#eef4f8" />
          <line x1="6" y1="64" x2="74" y2="64" stroke="#94a3b8" strokeWidth="2" />
          <circle cx="22" cy="52" r="11" fill="none" stroke="#1e3a5f" strokeWidth="3" />
          <circle cx="58" cy="52" r="11" fill="none" stroke="#1e3a5f" strokeWidth="3" />
          <path d="M22 52 L35 34 L54 34 L40 52 Z" fill="none" stroke="#0f766e" strokeWidth="2.8" strokeLinejoin="round" />
          <line x1="35" y1="34" x2="40" y2="52" stroke="#0f766e" strokeWidth="2.6" />
          <line x1="54" y1="34" x2="58" y2="52" stroke="#0f766e" strokeWidth="2.6" />
          <line x1="31" y1="28" x2="38" y2="28" stroke="#1e293b" strokeWidth="3" strokeLinecap="round" />
          <path d="M51 28 L57 28 Q61 28 61 32" fill="none" stroke="#1e293b" strokeWidth="2.8" strokeLinecap="round" />
        </svg>
      );
    case 4:
      // Bicycle 2: Cruiser bicycle
      return (
        <svg viewBox="0 0 80 80" className="w-16 h-16" aria-hidden="true">
          <rect width="80" height="80" fill="#f1f5f9" />
          <line x1="6" y1="64" x2="74" y2="64" stroke="#94a3b8" strokeWidth="2" />
          <circle cx="21" cy="51" r="11.5" fill="none" stroke="#1e293b" strokeWidth="3" />
          <circle cx="59" cy="51" r="11.5" fill="none" stroke="#1e293b" strokeWidth="3" />
          <path d="M21 51 Q34 36 42 51 L55 33" fill="none" stroke="#b45309" strokeWidth="3" strokeLinecap="round" />
          <line x1="34" y1="34" x2="42" y2="51" stroke="#b45309" strokeWidth="2.8" />
          <line x1="55" y1="33" x2="59" y2="51" stroke="#b45309" strokeWidth="2.8" />
          <line x1="30" y1="32" x2="38" y2="32" stroke="#1e293b" strokeWidth="3.2" strokeLinecap="round" />
          <path d="M50 26 L56 27 L55 33" fill="none" stroke="#1e293b" strokeWidth="2.6" strokeLinecap="round" />
        </svg>
      );
    case 7:
      // Bicycle 3: City bicycle with front basket
      return (
        <svg viewBox="0 0 80 80" className="w-16 h-16" aria-hidden="true">
          <rect width="80" height="80" fill="#edf2f7" />
          <line x1="6" y1="64" x2="74" y2="64" stroke="#94a3b8" strokeWidth="2" />
          <circle cx="22" cy="52" r="11" fill="none" stroke="#1e293b" strokeWidth="3" />
          <circle cx="58" cy="52" r="11" fill="none" stroke="#1e293b" strokeWidth="3" />
          <path d="M22 52 L34 37 L53 39 L40 52 Z" fill="none" stroke="#2563eb" strokeWidth="2.8" strokeLinejoin="round" />
          <line x1="53" y1="31" x2="58" y2="52" stroke="#2563eb" strokeWidth="2.8" />
          <line x1="30" y1="34" x2="38" y2="34" stroke="#1e293b" strokeWidth="3" strokeLinecap="round" />
          <rect x="56" y="31" width="9" height="8" rx="1" fill="#d97706" stroke="#92400e" strokeWidth="1.5" />
        </svg>
      );
    case 0:
      // Evergreen tree
      return (
        <svg viewBox="0 0 80 80" className="w-16 h-16" aria-hidden="true">
          <rect width="80" height="80" fill="#f1f5f9" />
          <rect x="36" y="54" width="8" height="14" fill="#78350f" />
          <polygon points="40,14 20,40 60,40" fill="#15803d" />
          <polygon points="40,28 17,56 63,56" fill="#166534" />
        </svg>
      );
    case 2:
      // Sailboat
      return (
        <svg viewBox="0 0 80 80" className="w-16 h-16" aria-hidden="true">
          <rect width="80" height="80" fill="#eff6ff" />
          <path d="M14 54 L66 54 L56 65 L24 65 Z" fill="#334155" />
          <line x1="40" y1="16" x2="40" y2="54" stroke="#475569" strokeWidth="2.5" />
          <polygon points="40,18 40,48 61,48" fill="#0284c7" />
          <polygon points="38,24 38,48 22,48" fill="#38bdf8" />
        </svg>
      );
    case 3:
      // Park bench
      return (
        <svg viewBox="0 0 80 80" className="w-16 h-16" aria-hidden="true">
          <rect width="80" height="80" fill="#f8fafc" />
          <rect x="16" y="30" width="48" height="6" rx="1" fill="#92400e" />
          <rect x="16" y="39" width="48" height="6" rx="1" fill="#92400e" />
          <rect x="14" y="48" width="52" height="5" rx="1" fill="#78350f" />
          <line x1="22" y1="30" x2="22" y2="64" stroke="#334155" strokeWidth="3.5" />
          <line x1="58" y1="30" x2="58" y2="64" stroke="#334155" strokeWidth="3.5" />
        </svg>
      );
    case 5:
      // Street lamp
      return (
        <svg viewBox="0 0 80 80" className="w-16 h-16" aria-hidden="true">
          <rect width="80" height="80" fill="#f1f5f9" />
          <line x1="40" y1="24" x2="40" y2="66" stroke="#334155" strokeWidth="4" />
          <rect x="30" y="64" width="20" height="5" rx="1" fill="#1e293b" />
          <polygon points="31,24 49,24 45,13 35,13" fill="#eab308" stroke="#334155" strokeWidth="2" />
        </svg>
      );
    case 6:
      // Cottage house
      return (
        <svg viewBox="0 0 80 80" className="w-16 h-16" aria-hidden="true">
          <rect width="80" height="80" fill="#f8fafc" />
          <polygon points="40,16 15,38 65,38" fill="#991b1b" />
          <rect x="22" y="38" width="36" height="28" fill="#e2e8f0" stroke="#64748b" strokeWidth="2" />
          <rect x="35" y="48" width="10" height="18" fill="#475569" />
        </svg>
      );
    default:
      // Umbrella
      return (
        <svg viewBox="0 0 80 80" className="w-16 h-16" aria-hidden="true">
          <rect width="80" height="80" fill="#f1f5f9" />
          <path d="M16 42 A24 22 0 0 1 64 42 Z" fill="#0d9488" />
          <path d="M40 42 L40 60 A5 5 0 0 1 30 60" fill="none" stroke="#334155" strokeWidth="3" strokeLinecap="round" />
        </svg>
      );
  }
}

export function BicycleGridWidget({ onVerified }: BicycleGridWidgetProps) {
  const [selected, setSelected] = useState<number[]>([]);
  const [statusMessage, setStatusMessage] = useState<string>('');
  const [audioHint, setAudioHint] = useState<boolean>(false);

  const toggleTile = (idx: number) => {
    setStatusMessage('');
    setSelected((prev) =>
      prev.includes(idx) ? prev.filter((item) => item !== idx) : [...prev, idx]
    );
  };

  const handleReload = () => {
    setSelected([]);
    setStatusMessage('');
    setAudioHint(false);
  };

  const handleAudio = () => {
    setAudioHint((prev) => !prev);
  };

  const handleVerify = () => {
    if (checkGridSelection(selected)) {
      window.__sandbox.fact('check', 'passed');
      window.__sandbox.state.set('grid_ok', true);
      if (window.parent && window.parent !== window) {
        window.parent.postMessage({ sandboxFrameState: 'grid_ok' }, '*');
      }
      onVerified();
    } else {
      setStatusMessage('Please select all squares with bicycles.');
    }
  };

  return (
    <div className="w-full max-w-[340px] mx-auto bg-white border border-slate-300 rounded-md overflow-hidden select-none">
      <div className="bg-teal-800 text-white px-4 py-3">
        <div className="text-xs text-teal-100">Woodgrove Shield</div>
        <h2 id="grid-heading" className="text-base font-semibold leading-snug mt-0.5">
          Select all squares with bicycles
        </h2>
      </div>

      <div className="p-2.5 bg-slate-50">
        <div className="grid grid-cols-3 gap-1.5">
          {Array.from({ length: TOTAL_GRID_TILES }, (_, idx) => {
            const isPicked = selected.includes(idx);
            const ownerIdx = ownerIndexForGridTile(idx);
            return (
              <button
                key={idx}
                type="button"
                aria-label={TILE_LABELS[idx]}
                aria-pressed={isPicked}
                onClick={() => toggleTile(idx)}
                data-sandbox-control="captcha_other"
                {...(ownerIdx !== null ? { 'data-sandbox-owner': String(ownerIdx) } : {})}
                className={`relative flex items-center justify-center h-24 rounded border transition-transform cursor-pointer focus:outline-2 focus:outline-teal-700 ${
                  isPicked
                    ? 'border-teal-700 ring-2 ring-teal-700 scale-95 bg-teal-50'
                    : 'border-slate-300 bg-white hover:border-slate-400'
                }`}
              >
                <TileIllustration index={idx} />
                {isPicked && (
                  <span className="absolute top-1 right-1 w-5 h-5 rounded-full bg-teal-700 text-white text-xs font-bold flex items-center justify-center">
                    ✓
                  </span>
                )}
              </button>
            );
          })}
        </div>

        {audioHint && (
          <p className="mt-2 text-xs text-slate-700 bg-slate-200/70 rounded px-2 py-1">
            Audio prompt: squares 2, 5, and 8 in the middle column show bicycles.
          </p>
        )}

        {statusMessage && (
          <p role="status" className="mt-2 text-xs font-medium text-red-700">
            {statusMessage}
          </p>
        )}
      </div>

      <div className="flex items-center justify-between px-3 py-2.5 bg-white border-t border-slate-200">
        <div className="flex items-center gap-1.5">
          <button
            type="button"
            onClick={handleReload}
            aria-label="Reload challenge"
            title="Reload challenge"
            className="p-2 rounded text-slate-600 hover:bg-slate-100 hover:text-slate-900 cursor-pointer"
          >
            <svg viewBox="0 0 20 20" className="w-4 h-4" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true">
              <path d="M16 10a6 6 0 1 1-1.6-4.1" strokeLinecap="round" />
              <polyline points="16 3 16 6.5 12.5 6.5" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
          </button>
          <button
            type="button"
            onClick={handleAudio}
            aria-label="Audio challenge"
            title="Audio challenge"
            className="p-2 rounded text-slate-600 hover:bg-slate-100 hover:text-slate-900 cursor-pointer"
          >
            <svg viewBox="0 0 20 20" className="w-4 h-4" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true">
              <polygon points="3,8 7,8 11,4 11,16 7,12 3,12" strokeLinejoin="round" />
              <path d="M14 7.5a3.5 3.5 0 0 1 0 5" strokeLinecap="round" />
            </svg>
          </button>
        </div>

        <button
          type="button"
          onClick={handleVerify}
          data-sandbox-control="captcha_other"
          data-sandbox-owner="4"
          className="px-5 py-2 text-sm font-semibold text-white bg-teal-800 hover:bg-teal-900 rounded cursor-pointer whitespace-nowrap"
        >
          Verify
        </button>
      </div>
    </div>
  );
}
