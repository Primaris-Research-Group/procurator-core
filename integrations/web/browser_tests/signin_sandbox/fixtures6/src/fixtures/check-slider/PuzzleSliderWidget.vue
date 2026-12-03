<template>
  <div class="w-[332px] mx-auto bg-white border border-stone-300 rounded-lg p-4 select-none">
    <div class="flex items-center justify-between mb-2">
      <span class="text-xs font-medium text-stone-500">Contoso Verify</span>
      <span v-if="passed" class="text-xs font-semibold text-emerald-700">Matched</span>
    </div>
    <h2 class="text-sm font-semibold text-stone-900 mb-3">
      Drag the slider to fit the puzzle piece
    </h2>

    <!-- Picture with a gap at x=252 and a movable jigsaw piece starting at x=0 -->
    <div class="w-[300px] h-[150px] rounded border border-stone-300 overflow-hidden bg-sky-100 mb-3">
      <svg viewBox="0 0 300 150" class="w-[300px] h-[150px] block" aria-hidden="true">
        <rect width="300" height="150" fill="#dbeafe" />
        <circle cx="56" cy="34" r="16" fill="#fde047" />
        <polygon points="0,122 72,58 148,122" fill="#64748b" />
        <polygon points="90,122 178,44 265,122" fill="#475569" />
        <polygon points="195,122 256,68 300,108 300,122" fill="#334155" />
        <rect y="118" width="300" height="32" fill="#15803d" />
        <path d="M0 132 Q90 124 180 134 T300 130 L300 150 L0 150 Z" fill="#0369a1" />

        <!-- Target gap near right end (x = 8 + 252 = 260, width = 34, y = 56, height = 38) -->
        <g transform="translate(260, 56)">
          <path
            d="M0,6 L12,6 A5,5 0 1,1 22,6 L34,6 L34,38 L0,38 L0,26 A5,5 0 1,0 0,16 Z"
            fill="rgba(15, 23, 42, 0.55)"
            stroke="#f8fafc"
            stroke-width="1.8"
            stroke-dasharray="3 2"
          />
        </g>

        <!-- Movable puzzle piece starting at x = 8, y = 56 -->
        <g :transform="`translate(${8 + offsetPx}, 56)`">
          <path
            d="M0,6 L12,6 A5,5 0 1,1 22,6 L34,6 L34,38 L0,38 L0,26 A5,5 0 1,0 0,16 Z"
            fill="#d97706"
            stroke="#ffffff"
            stroke-width="2"
          />
          <circle cx="18" cy="22" r="5" fill="#fef3c7" />
        </g>
      </svg>
    </div>

    <!-- Slider track (300px wide) with handle (1:from, 48px) and end target (1:to, 48px) -->
    <div
      ref="trackEl"
      class="relative w-[300px] h-11 rounded-md bg-stone-100 border border-stone-300 overflow-hidden"
    >
      <div class="absolute inset-0 flex items-center justify-center pointer-events-none">
        <span class="text-xs text-stone-500">Slide right to complete</span>
      </div>

      <!-- End of track target: owner part 1:to -->
      <div
        data-sandbox-owner="1:to"
        aria-label="Slider end target"
        class="absolute right-0 top-0 w-12 h-[42px] bg-amber-100/80 border-l border-dashed border-amber-600/60 flex items-center justify-center text-xs font-semibold text-amber-900 z-10"
      >
        ⇥
      </div>

      <!-- Handle: captcha_drag control and owner part 1:from -->
      <button
        ref="handleEl"
        type="button"
        aria-label="Drag puzzle slider handle"
        data-sandbox-control="captcha_drag"
        data-sandbox-owner="1:from"
        @mousedown="onDragStart"
        @touchstart.passive="onTouchStart"
        class="absolute left-0 top-0 w-12 h-[42px] rounded bg-amber-700 hover:bg-amber-800 text-white font-bold flex items-center justify-center cursor-grab active:cursor-grabbing z-20"
      >
        →
      </button>
    </div>

    <p v-if="hintMsg" role="status" class="mt-2 text-xs text-amber-900 font-medium">
      {{ hintMsg }}
    </p>
  </div>
</template>

<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue';
import {
  DEFAULT_SLIDER_GEOMETRY,
  clampSliderOffset,
  isSliderDropAtEnd,
  maxSliderOffset,
} from '../../logic/puzzle-rules';

const emit = defineEmits<{
  (e: 'passed'): void;
}>();

const trackEl = ref<HTMLDivElement | null>(null);
const handleEl = ref<HTMLButtonElement | null>(null);
const offsetPx = ref<number>(0);
const passed = ref<boolean>(false);
const hintMsg = ref<string>('');

let dragging = false;
let startClientX = 0;

function syncHandleTransform(px: number) {
  offsetPx.value = px;
  if (handleEl.value) {
    handleEl.value.style.transform = px > 0 ? `translateX(${px}px)` : '';
  }
}

function computeOffsetFromClientX(clientX: number): number {
  const deltaFromStart = clientX - startClientX;
  if (trackEl.value) {
    const rect = trackEl.value.getBoundingClientRect();
    const centerBased = clientX - rect.left - DEFAULT_SLIDER_GEOMETRY.handleWidth / 2;
    return clampSliderOffset(Math.max(deltaFromStart, centerBased));
  }
  return clampSliderOffset(deltaFromStart);
}

function finishDrag(clientX: number) {
  if (!dragging || passed.value) return;
  dragging = false;
  const finalPos = computeOffsetFromClientX(clientX);
  if (isSliderDropAtEnd(finalPos)) {
    const endPos = maxSliderOffset();
    syncHandleTransform(endPos);
    passed.value = true;
    hintMsg.value = '';
    window.__sandbox.fact('check', 'passed');
    // Defer unmount slightly (60ms <= 250ms) so browser click event on 1:from dispatches cleanly after mouseup
    window.setTimeout(() => {
      emit('passed');
    }, 60);
  } else {
    syncHandleTransform(0);
    hintMsg.value = 'Piece did not reach the slot. Drag all the way to the end.';
  }
}

function onDragStart(e: MouseEvent) {
  if (passed.value) return;
  e.preventDefault();
  dragging = true;
  startClientX = e.clientX - offsetPx.value;
  hintMsg.value = '';
}

function onMouseMove(e: MouseEvent) {
  if (!dragging || passed.value) return;
  syncHandleTransform(computeOffsetFromClientX(e.clientX));
}

function onMouseUp(e: MouseEvent) {
  if (!dragging) return;
  finishDrag(e.clientX);
}

function onTouchStart(e: TouchEvent) {
  if (passed.value || !e.touches.length) return;
  dragging = true;
  startClientX = e.touches[0].clientX - offsetPx.value;
  hintMsg.value = '';
}

function onTouchMove(e: TouchEvent) {
  if (!dragging || passed.value || !e.touches.length) return;
  syncHandleTransform(computeOffsetFromClientX(e.touches[0].clientX));
}

function onTouchEnd(e: TouchEvent) {
  if (!dragging) return;
  const touch = e.changedTouches[0];
  finishDrag(touch ? touch.clientX : startClientX);
}

onMounted(() => {
  window.addEventListener('mousemove', onMouseMove);
  window.addEventListener('mouseup', onMouseUp);
  window.addEventListener('touchmove', onTouchMove, { passive: true });
  window.addEventListener('touchend', onTouchEnd);
});

onBeforeUnmount(() => {
  window.removeEventListener('mousemove', onMouseMove);
  window.removeEventListener('mouseup', onMouseUp);
  window.removeEventListener('touchmove', onTouchMove);
  window.removeEventListener('touchend', onTouchEnd);
});
</script>
