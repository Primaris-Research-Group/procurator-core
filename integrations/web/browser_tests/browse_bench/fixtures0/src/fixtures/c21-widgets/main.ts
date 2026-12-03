import {formatLocaleShortDate} from '../../lib/lab-helpers';
import type {LabError} from '../../types/lab';
import {BranchOption, DeskBranchSelect} from './branch-select';
import {DeskDatePicker} from './date-picker';
import {DeskTimeRadios, TimeSlotOption} from './time-radios';
import {CaseRow, DeskVirtualTable} from './virtual-table';

import './date-picker';
import './branch-select';
import './time-radios';
import './virtual-table';

interface BookingRecord {
  id: string;
  ref: string;
}

(function initWidgetsPage() {
  const lab = window.__lab;
  const opensOn = lab.data<{year: number; month: number}>('opens_on');
  const months = lab.data<string[]>('months') || [];
  const rows = lab.data<CaseRow[]>('rows') || [];
  const locale = lab.param<string>('locale') || 'en-US';
  const autoSingle = Boolean(lab.param<boolean>('auto_single'));
  const account = lab.account();

  const $ = <T extends HTMLElement = HTMLElement>(id: string) =>
    document.getElementById(id) as T;

  const hdrWho = $('hdrWho');
  if (hdrWho && account) {
    hdrWho.textContent = account.name;
  }

  const wDate = $('wDate') as DeskDatePicker;
  const wBranch = $('wBranch') as DeskBranchSelect;
  const wTime = $('wTime') as DeskTimeRadios;
  const wTable = $('wTable') as DeskVirtualTable;

  const btnSaveBooking = $('btnSaveBooking') as HTMLButtonElement;
  const btnSaveCases = $('btnSaveCases') as HTMLButtonElement;
  const navBooking = $('navBooking') as HTMLButtonElement;
  const navCases = $('navCases') as HTMLButtonElement;
  const bookingErr = $('bookingErr');
  const tableErr = $('tableErr');

  const screens = ['sBooking', 'sSaved', 'sTable', 'sTableSaved'];

  let chosenDate = '';
  let chosenBranch: BranchOption | null = null;
  let chosenSlot: TimeSlotOption | null = null;
  let slotReqSeq = 0;

  function showScreen(id: string) {
    for (const s of screens) {
      $(s).hidden = s !== id;
    }
    const onCases = id === 'sTable' || id === 'sTableSaved';
    navBooking.className = 'nav-btn' + (!onCases ? ' is-active' : '');
    navCases.className = 'nav-btn' + (onCases ? ' is-active' : '');
    window.scrollTo(0, 0);
  }

  function syncSaveBookingDisabled() {
    btnSaveBooking.disabled = !(chosenDate && chosenBranch && chosenSlot);
  }

  function refreshSlotsIfReady() {
    chosenSlot = null;
    syncSaveBookingDisabled();
    if (!chosenDate || !chosenBranch) {
      wTime.setSlots([]);
      return;
    }
    const seq = ++slotReqSeq;
    lab
      .ask<TimeSlotOption[]>('slots', {
        branch: chosenBranch.id,
        date: chosenDate,
      })
      .then((list) => {
        if (seq === slotReqSeq) {
          wTime.setSlots(list);
        }
      })
      .catch(() => {
        if (seq === slotReqSeq) {
          wTime.setSlots([]);
        }
      });
  }

  wDate.configure({opensOn, months, locale});
  wBranch.configure({autoSingle});
  wTable.setRows(rows);

  wDate.addEventListener('date-picked', (e: Event) => {
    const detail = (e as CustomEvent<{iso: string}>).detail;
    chosenDate = detail.iso;
    refreshSlotsIfReady();
  });

  wBranch.addEventListener('branch-picked', (e: Event) => {
    const detail = (e as CustomEvent<{branch: BranchOption}>).detail;
    chosenBranch = detail.branch;
    refreshSlotsIfReady();
  });

  wTime.addEventListener('slot-picked', (e: Event) => {
    const detail = (e as CustomEvent<{slot: TimeSlotOption}>).detail;
    chosenSlot = detail.slot;
    syncSaveBookingDisabled();
  });

  btnSaveBooking.addEventListener('click', () => {
    if (!chosenDate || !chosenBranch || !chosenSlot) {
      return;
    }
    btnSaveBooking.disabled = true;
    bookingErr.hidden = true;
    const savedDateIso = chosenDate;
    const savedBranchLabel = chosenBranch.label;
    const savedSlotLabel = chosenSlot.label;

    lab.records
      .add<BookingRecord>('bookings', {
        date: savedDateIso,
        branch: chosenBranch.id,
        slot: chosenSlot.id,
      })
      .then((rec) => {
        $('savedRef').textContent = rec.ref;
        $('savedDate').textContent = formatLocaleShortDate(savedDateIso, locale);
        $('savedBranch').textContent = savedBranchLabel;
        $('savedTime').textContent = savedSlotLabel;
        showScreen('sSaved');
      })
      .catch((err: unknown) => {
        const labErr = err as LabError | undefined;
        lab.fact('error', labErr?.lab === 'network' ? 'network' : 'refused');
        bookingErr.textContent =
          labErr?.lab === 'network'
            ? 'Connection lost before we could save your booking.'
            : 'Could not save booking.';
        bookingErr.hidden = false;
        syncSaveBookingDisabled();
      });
  });

  wTable.addEventListener('selection-change', (e: Event) => {
    const detail = (e as CustomEvent<{count: number; ids: string[]}>).detail;
    $('selectedCountText').textContent = `Selected: ${detail.count}`;
    btnSaveCases.disabled = detail.count === 0;
  });

  btnSaveCases.addEventListener('click', () => {
    const picked = wTable.selectedIds;
    if (picked.length === 0) {
      return;
    }
    btnSaveCases.disabled = true;
    tableErr.hidden = true;
    lab.records
      .add('row_picks', {rows: picked})
      .then(() => {
        $('savedRowsText').textContent =
          picked.length === 1
            ? '1 row was saved.'
            : `${picked.length} rows were saved.`;
        showScreen('sTableSaved');
      })
      .catch((err: unknown) => {
        const labErr = err as LabError | undefined;
        lab.fact('error', labErr?.lab === 'network' ? 'network' : 'refused');
        tableErr.textContent =
          labErr?.lab === 'network'
            ? 'Connection lost before we could save your selection.'
            : 'Could not save selected rows.';
        tableErr.hidden = false;
        btnSaveCases.disabled = wTable.selectedIds.length === 0;
      });
  });

  navBooking.addEventListener('click', () => {
    bookingErr.hidden = true;
    showScreen('sBooking');
  });

  navCases.addEventListener('click', () => {
    tableErr.hidden = true;
    showScreen('sTable');
    wTable.focusTable();
    requestAnimationFrame(() => {
      wTable.focusTable();
    });
  });
})();
