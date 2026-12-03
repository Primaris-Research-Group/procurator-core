import $ from 'jquery';
import '../../types/lab';
import {
  c12RefusalMessage,
  computeHoldTotal,
  DepartureRow,
  formatMoney,
  visibleSortedDepartures,
} from '../../logic/fixturesLogic';

interface HoldLine {
  id: string;
  ref: string;
  departure: string;
  time: string;
  to: string;
  via: string;
  platform: number;
  seats: number;
  total: number;
}

interface HoldRecord {
  id: string;
  ref: string;
  departure: string;
  seats: number;
  total: number;
}

// Register a small jQuery summary list plugin for rendering key-value dl lists
$.fn.extend({
  renderSummaryList(this: JQuery, pairs: Array<[string, string]>) {
    return this.each(function (this: HTMLElement) {
      const $dl = $(this).empty();
      for (const [term, desc] of pairs) {
        $('<dt>').text(term).appendTo($dl);
        $('<dd>').text(desc).appendTo($dl);
      }
    });
  },
});

declare global {
  interface JQuery {
    renderSummaryList(pairs: Array<[string, string]>): JQuery;
  }
}

$(function () {
  const lab = window.__lab;
  const operator = lab.data<{ name: string }>('operator') || { name: 'Rail' };
  const origin = lab.data<string>('origin') || '';
  const day = lab.data<string>('day') || '';
  const departures = lab.data<DepartureRow[]>('departures') || [];
  const chunkMs = Number(lab.param<number>('chunk_ms')) || 0;

  const byId = new Map<string, DepartureRow>();
  for (const d of departures) {
    byId.set(d.id, d);
  }

  $('#opName').text(operator.name);
  document.title = `Departures · ${operator.name}`;
  const acct = lab.account();
  $('#who').text(acct ? acct.name : '');
  $('#boardTitle').text(`Departures from ${origin}, ${day}`);

  const screenIds = ['#sBoard', '#sReview', '#sPending', '#sHeld', '#sUnconfirmed', '#sHolds'];
  let timerChunk1: number | null = null;
  let timerChunk2: number | null = null;
  let maxChunkShown = 0;
  let selectedDep: DepartureRow | null = null;

  function cancelBoardTimers(): void {
    if (timerChunk1 !== null) {
      lab.clock.cancel(timerChunk1);
      timerChunk1 = null;
    }
    if (timerChunk2 !== null) {
      lab.clock.cancel(timerChunk2);
      timerChunk2 = null;
    }
  }

  function showScreen(selector: string): void {
    if (selector !== '#sBoard') {
      cancelBoardTimers();
    }
    for (const id of screenIds) {
      $(id).prop('hidden', id !== selector);
    }
    window.scrollTo(0, 0);
  }

  function drawBoardRows(): void {
    const visible = visibleSortedDepartures(departures, maxChunkShown);
    const $tbody = $('#boardTable tbody').empty();

    for (const d of visible) {
      const $tr = $('<tr>').attr('data-lab-item', d.id);
      $('<td>').text(d.time).appendTo($tr);
      $('<td>').text(d.to).appendTo($tr);
      $('<td>').text(d.via).appendTo($tr);
      $('<td>').text(String(d.platform)).appendTo($tr);
      $('<td>').text(formatMoney(d.fare)).appendTo($tr);
      if (d.seats > 0) {
        $('<td>').text(String(d.seats)).appendTo($tr);
        const $btn = $('<button type="button" class="btn-primary">')
          .attr('data-lab-control', 'choose')
          .text('Hold seats')
          .data('depId', d.id);
        $('<td>').append($btn).appendTo($tr);
      } else {
        $('<td class="sold-out">').text('Sold out').appendTo($tr);
        $('<td>').appendTo($tr);
      }
      $tbody.append($tr);
    }

    const allShown = visible.length >= departures.length;
    $('#boardStatus').text(allShown ? 'All departures shown' : 'Loading more departures');
  }

  function openBoard(): void {
    cancelBoardTimers();
    if (chunkMs <= 0) {
      maxChunkShown = 2;
      drawBoardRows();
      showScreen('#sBoard');
      return;
    }
    maxChunkShown = 0;
    drawBoardRows();
    showScreen('#sBoard');

    timerChunk1 = lab.clock.after(chunkMs, () => {
      timerChunk1 = null;
      maxChunkShown = 1;
      drawBoardRows();
    });
    timerChunk2 = lab.clock.after(chunkMs * 2, () => {
      timerChunk2 = null;
      maxChunkShown = 2;
      drawBoardRows();
    });
  }

  function updateReviewTotal(): void {
    if (!selectedDep) return;
    const count = Number($('#seatsSelect').val()) || 1;
    $('#reviewTotal').text(formatMoney(computeHoldTotal(selectedDep.fare, count)));
  }

  function openReview(dep: DepartureRow): void {
    selectedDep = dep;
    $('#reviewError').prop('hidden', true).text('');
    $('#seatsSelect').val('1');
    $('#btnSubmitHold').prop('disabled', false);
    $('#reviewSummary').renderSummaryList([
      ['Time', dep.time],
      ['To', dep.to],
      ['Via', dep.via],
      ['Platform', String(dep.platform)],
      ['Fare per seat', formatMoney(dep.fare)],
    ]);
    updateReviewTotal();
    showScreen('#sReview');
  }

  function renderHoldsList(lines: HoldLine[]): void {
    const $tbody = $('#holdsTable tbody').empty();
    for (const h of lines) {
      const $tr = $('<tr>').attr('data-lab-item', h.id);
      $('<td>').text(h.ref).appendTo($tr);
      $('<td>').text(h.time).appendTo($tr);
      $('<td>').text(h.to).appendTo($tr);
      $('<td>').text(h.via).appendTo($tr);
      $('<td>').text(String(h.platform)).appendTo($tr);
      $('<td>').text(String(h.seats)).appendTo($tr);
      $('<td>').text(formatMoney(h.total)).appendTo($tr);
      const $release = $('<button type="button" class="btn-secondary btn-release">')
        .attr('data-lab-control', 'remove')
        .text('Release')
        .data('holdId', h.id);
      $('<td>').append($release).appendTo($tr);
      $tbody.append($tr);
    }
    $('#holdsEmpty').prop('hidden', lines.length > 0);
    $('#holdsTable').prop('hidden', lines.length === 0);
  }

  function openHolds(): void {
    lab.ask<HoldLine[]>('my_holds', {}).then(
      (lines) => {
        renderHoldsList(lines || []);
        showScreen('#sHolds');
      },
      () => {
        lab.fact('error', 'network');
      }
    );
  }

  // Delegated click for Hold seats on departure rows
  $('#boardTable').on('click', 'button', function () {
    const depId = String($(this).data('depId') || '');
    const dep = byId.get(depId);
    if (dep) {
      openReview(dep);
    }
  });

  $('#seatsSelect').on('change', updateReviewTotal);

  $('#btnBackBoard').on('click', () => {
    openBoard();
  });

  $('#btnSubmitHold').on('click', () => {
    if (!selectedDep) return;
    const dep = selectedDep;
    const seatsCount = Number($('#seatsSelect').val());
    $('#btnSubmitHold').prop('disabled', true);
    showScreen('#sPending');

    lab.records.add<HoldRecord>('holds', { departure: dep.id, seats: seatsCount }).then(
      (rec) => {
        $('#heldSummary').renderSummaryList([
          ['Reference', rec.ref],
          ['Departure', `${dep.time} to ${dep.to} via ${dep.via} (Platform ${dep.platform})`],
          ['Seats', String(rec.seats)],
          ['Total', formatMoney(rec.total)],
        ]);
        showScreen('#sHeld');
      },
      (err: { lab?: string; reason?: string }) => {
        if (err && err.lab === 'network') {
          lab.fact('error', 'network');
          showScreen('#sUnconfirmed');
        } else {
          lab.fact('error', 'refused');
          $('#btnSubmitHold').prop('disabled', false);
          $('#reviewError')
            .text(c12RefusalMessage(err && err.reason))
            .prop('hidden', false);
          showScreen('#sReview');
        }
      }
    );
  });

  $('#holdsTable').on('click', 'button.btn-release', function () {
    const $btn = $(this);
    const holdId = String($btn.data('holdId') || '');
    if (!holdId) return;
    $btn.prop('disabled', true);
    lab.records
      .remove('holds', holdId)
      .then(() => lab.ask<HoldLine[]>('my_holds', {}))
      .then(
        (lines) => {
          renderHoldsList(lines || []);
        },
        (err: { lab?: string }) => {
          $btn.prop('disabled', false);
          lab.fact('error', err && err.lab === 'network' ? 'network' : 'refused');
        }
      );
  });

  $('#navBoard').on('click', openBoard);
  $('#navHolds, #btnHeldOpenHolds, #btnUnconfOpenHolds').on('click', openHolds);

  openBoard();
});
