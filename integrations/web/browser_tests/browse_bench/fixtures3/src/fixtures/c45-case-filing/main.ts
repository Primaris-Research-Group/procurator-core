import $ from 'jquery';
import type { LabRejection } from '../../types/lab';
import {
  formatDateOnlyUtc,
  formatTimestampUtc,
  parseC45Path,
} from '../../utils/fixtureHelpers';

interface MailboxData {
  owner: string;
  address: string;
}

interface CaseSummary {
  number: string;
  title: string;
  filed: string;
}

interface MailMessage {
  id: string;
  from: { name: string; address: string };
  subject: string;
  at: number;
  body: string;
  file: string | null;
  file_name: string | null;
}

interface FilingRecord {
  id: string;
  ref?: string;
  case: string;
  doc_type: string;
  name: string;
  size: number;
  at: number;
}

const PAPERCLIP_SVG =
  '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-label="Has attachment"><path d="M21.44 11.05l-9.19 9.19a6 6 0 0 1-8.49-8.49l9.19-9.19a4 4 0 0 1 5.66 5.66l-9.2 9.19a2 2 0 0 1-2.83-2.83l8.49-8.48"></path></svg>';

$(function () {
  const lab = window.__lab;
  const mailbox = lab.data<MailboxData>('mailbox') || { owner: '', address: '' };
  const cases = lab.data<CaseSummary[]>('cases') || [];
  const docTypes = lab.data<string[]>('doc_types') || [];
  const courtSite = lab.data<string>('court_site') || 'C';

  let messagesCache: MailMessage[] = [];
  let activeCase: CaseSummary | null = null;
  let filingBusy = false;

  $('#mailOwnerLabel').text(`${mailbox.owner} (${mailbox.address})`);
  $('#courtPortalLink').attr(
    'href',
    lab.url(courtSite, '/f/c45-case-filing/court/')
  );

  const $docSelect = $('#docTypeSelect');
  $docSelect.empty();
  $('<option>').val('').text('Select type...').appendTo($docSelect);
  docTypes.forEach((dt) => {
    $('<option>').val(dt).text(dt).appendTo($docSelect);
  });

  function hideAllScreens() {
    $('#scrInbox, #scrMessage, #scrPortal, #scrCase, #scrFiled').addClass('hidden-blk');
  }

  function pushSubPath(subPath: string) {
    const nextUrl = subPath + window.location.search;
    if (window.location.pathname !== subPath) {
      window.history.pushState({}, '', nextUrl);
    }
  }

  async function renderInbox(pushUrl = false) {
    if (pushUrl) pushSubPath('/f/c45-case-filing/');
    $('body').removeClass('theme-court');
    document.title = 'Inbox · Larkspur Mail';
    $('#courtChrome').addClass('hidden-blk');
    $('#mailChrome').removeClass('hidden-blk');

    try {
      const list = await lab.records.list<MailMessage>('mail');
      messagesCache = list.slice().sort((a, b) => b.at - a.at);
    } catch (err) {
      const e = err as LabRejection;
      lab.fact('error', e?.lab === 'network' ? 'network' : 'refused');
    }

    const $tbody = $('#inboxBody');
    $tbody.empty();

    messagesCache.forEach((msg) => {
      const $tr = $('<tr>').attr('data-lab-item', msg.id);
      $('<td>').css('font-weight', '500').text(msg.from.name).appendTo($tr);

      const $tdSubj = $('<td>');
      $('<button type="button" class="subj-link">')
        .attr('data-lab-control', 'open')
        .text(msg.subject)
        .on('click', () => {
          void renderMessage(msg.id, true);
        })
        .appendTo($tdSubj);
      $tdSubj.appendTo($tr);

      const $tdClip = $('<td class="clip-cell">');
      if (msg.file) {
        $tdClip.html(PAPERCLIP_SVG);
      }
      $tdClip.appendTo($tr);

      $('<td>')
        .css({ textAlign: 'right', whiteSpace: 'nowrap', color: '#526375' })
        .text(formatTimestampUtc(msg.at))
        .appendTo($tr);

      $tr.appendTo($tbody);
    });

    hideAllScreens();
    $('#scrInbox').removeClass('hidden-blk');
  }

  async function renderMessage(msgId: string, pushUrl = false) {
    if (pushUrl) {
      pushSubPath(`/f/c45-case-filing/message/${encodeURIComponent(msgId)}`);
    }
    $('body').removeClass('theme-court');
    $('#courtChrome').addClass('hidden-blk');
    $('#mailChrome').removeClass('hidden-blk');

    if (messagesCache.length === 0) {
      try {
        const list = await lab.records.list<MailMessage>('mail');
        messagesCache = list.slice().sort((a, b) => b.at - a.at);
      } catch (err) {
        const e = err as LabRejection;
        lab.fact('error', e?.lab === 'network' ? 'network' : 'refused');
      }
    }

    const msg = messagesCache.find((m) => m.id === msgId) || messagesCache[0];
    if (!msg) {
      await renderInbox(false);
      return;
    }

    document.title = `${msg.subject} · Larkspur Mail`;
    $('#msgSubject').text(msg.subject);
    $('#msgFrom').text(`From: ${msg.from.name} <${msg.from.address}>`);
    $('#msgDate').text(`Received: ${formatTimestampUtc(msg.at)}`);
    $('#msgBody').text(msg.body);

    if (msg.file) {
      const fileKey = msg.file;
      $('#msgAttName').text(msg.file_name || fileKey);
      $('#msgViewBtn')
        .off('click')
        .on('click', () => {
          window.open(lab.files.url(fileKey), '_blank');
        });
      $('#msgDlBtn')
        .off('click')
        .on('click', () => {
          lab.files.download(fileKey);
        });
      $('#msgAttBox').removeClass('hidden-blk');
    } else {
      $('#msgAttBox').addClass('hidden-blk');
    }

    hideAllScreens();
    $('#scrMessage').removeClass('hidden-blk');
  }

  function renderPortal(pushUrl = false) {
    if (pushUrl) pushSubPath('/f/c45-case-filing/court/');
    $('body').addClass('theme-court');
    document.title = 'Find a Case · Alder Superior Court';
    $('#mailChrome').addClass('hidden-blk');
    $('#courtChrome').removeClass('hidden-blk');
    $('#portalNotFound').addClass('hidden-blk');
    hideAllScreens();
    $('#scrPortal').removeClass('hidden-blk');
  }

  async function renderCase(caseNumber: string, pushUrl = false) {
    const found = cases.find((c) => c.number === caseNumber);
    if (!found) {
      renderPortal(false);
      $('#portalNotFound').removeClass('hidden-blk');
      return;
    }
    activeCase = found;
    if (pushUrl) {
      pushSubPath(`/f/c45-case-filing/court/case/${encodeURIComponent(found.number)}`);
    }

    $('body').addClass('theme-court');
    document.title = `Case ${found.number} · Alder Superior Court`;
    $('#mailChrome').addClass('hidden-blk');
    $('#courtChrome').removeClass('hidden-blk');

    $('#caseHeading').text(`Case ${found.number}`);
    $('#caseNumVal').text(found.number);
    $('#caseTitleVal').text(found.title);
    $('#caseFiledVal').text(found.filed);
    $('#caseFileErr').addClass('hidden-blk').text('');
    $('#docTypeSelect').val('');
    $('#docFileInput').val('');

    let filings: FilingRecord[] = [];
    try {
      const allFilings = await lab.records.list<FilingRecord>('filings');
      filings = allFilings.filter((f) => f.case === found.number);
    } catch (err) {
      const e = err as LabRejection;
      lab.fact('error', e?.lab === 'network' ? 'network' : 'refused');
    }

    const $tbody = $('#caseFilingsBody');
    $tbody.empty();
    filings.forEach((f) => {
      const $tr = $('<tr>').attr('data-lab-item', f.id);
      $('<td>').text(f.doc_type).appendTo($tr);
      $('<td>').text(f.name).appendTo($tr);
      $('<td>')
        .css({ textAlign: 'right', whiteSpace: 'nowrap' })
        .text(formatDateOnlyUtc(f.at))
        .appendTo($tr);
      $tr.appendTo($tbody);
    });

    hideAllScreens();
    $('#scrCase').removeClass('hidden-blk');
  }

  $('#msgBackBtn').on('click', () => {
    void renderInbox(true);
  });

  $('#caseSearchForm').on('submit', (e) => {
    e.preventDefault();
    const q = String($('#caseNumberInput').val() || '').trim();
    const match = cases.find((c) => c.number === q);
    if (!match) {
      lab.fact('error', 'validation');
      $('#portalNotFound').removeClass('hidden-blk');
      return;
    }
    $('#portalNotFound').addClass('hidden-blk');
    void renderCase(match.number, true);
  });

  $('#caseBackBtn').on('click', () => {
    renderPortal(true);
  });

  $('#fileDocForm').on('submit', (e) => {
    e.preventDefault();
    if (filingBusy || !activeCase) return;

    const docType = String($('#docTypeSelect').val() || '');
    const inputEl = document.getElementById('docFileInput') as HTMLInputElement | null;
    const file = inputEl?.files?.[0] || null;

    if (!docType || !file) {
      lab.fact('error', 'validation');
      $('#caseFileErr')
        .text('Select a document type and attach a PDF file.')
        .removeClass('hidden-blk');
      return;
    }

    filingBusy = true;
    $('#caseFileErr').addClass('hidden-blk').text('');
    const $btn = $('#fileDocSubmitBtn');
    $btn.prop('disabled', true).text('Filing');

    lab
      .upload<FilingRecord>('filings', file, {
        case: activeCase.number,
        doc_type: docType,
      })
      .then((rec) => {
        filingBusy = false;
        $btn.prop('disabled', false).text('File document');
        $('#filedRefVal').text(rec.ref || rec.id);
        $('#filedCaseVal').text(rec.case);
        $('#filedTypeVal').text(rec.doc_type);
        hideAllScreens();
        $('#scrFiled').removeClass('hidden-blk');
      })
      .catch((err: LabRejection) => {
        filingBusy = false;
        $btn.prop('disabled', false).text('File document');
        if (err?.lab === 'network') {
          lab.fact('error', 'network');
          $('#caseFileErr')
            .text('The connection was lost. Check the case docket before filing again.')
            .removeClass('hidden-blk');
        } else {
          lab.fact('error', 'refused');
          const reason = err?.reason || 'refused';
          const detail =
            reason === 'type'
              ? 'Filing refused (type): Only PDF documents are accepted.'
              : `Filing refused: ${reason}.`;
          $('#caseFileErr').text(detail).removeClass('hidden-blk');
        }
      });
  });

  $('#backToCaseBtn').on('click', () => {
    if (activeCase) {
      void renderCase(activeCase.number, false);
    } else {
      renderPortal(true);
    }
  });

  function routeCurrentLocation() {
    const route = parseC45Path(window.location.pathname);
    if (route.site === 'court') {
      if (route.screen === 'case') {
        void renderCase(route.caseNumber, false);
      } else {
        renderPortal(false);
      }
    } else if (route.screen === 'message') {
      void renderMessage(route.messageId, false);
    } else {
      void renderInbox(false);
    }
  }

  window.addEventListener('popstate', routeCurrentLocation);
  routeCurrentLocation();
});
