import React, { useEffect, useState } from 'react';
import type { LabRejection } from '../../types/lab';
import { formatFileSize } from '../../utils/fixtureHelpers';

interface ApplicantData {
  name: string;
}

interface SlotDef {
  id: string;
  label: string;
}

interface LockerDoc {
  id: string;
  folder: string;
  name: string;
  modified: string;
  size: number;
  file: string;
}

interface ApplicationRec {
  id: string;
  ref: string;
  title: string;
  status: string;
}

interface AttachmentRec {
  id: string;
  slot: string;
  source: 'locker' | 'upload';
  locker?: string;
  name: string;
  folder?: string;
  size: number;
}

type ScreenId = 'application' | 'picker' | 'review' | 'submitted';

export default function PermitAttachmentsApp() {
  const lab = window.__lab;
  const applicant = lab.data<ApplicantData>('applicant') || { name: '' };
  const slots = lab.data<SlotDef[]>('slots') || [];
  const locker = lab.data<LockerDoc[]>('locker') || [];

  const [ready, setReady] = useState(false);
  const [appRec, setAppRec] = useState<ApplicationRec | null>(null);
  const [attachments, setAttachments] = useState<AttachmentRec[]>([]);
  const [screen, setScreen] = useState<ScreenId>('application');
  const [pickerSlotId, setPickerSlotId] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [slotErrors, setSlotErrors] = useState<Record<string, string>>({});
  const [fileInputVersion, setFileInputVersion] = useState<Record<string, number>>({});
  const [pickerError, setPickerError] = useState('');
  const [reviewError, setReviewError] = useState('');

  useEffect(() => {
    let active = true;
    Promise.all([
      lab.records.list<ApplicationRec>('applications'),
      lab.records.list<AttachmentRec>('attachments'),
    ]).then(
      ([apps, atts]) => {
        if (!active) return;
        const firstApp = apps[0] || null;
        setAppRec(firstApp);
        setAttachments(atts);
        if (firstApp && firstApp.status === 'submitted') {
          setScreen('submitted');
        }
        setReady(true);
      },
      (err: LabRejection) => {
        if (!active) return;
        lab.fact('error', err?.lab === 'network' ? 'network' : 'refused');
        setReady(true);
      }
    );
    return () => {
      active = false;
    };
  }, [lab]);

  const attachmentForSlot = (slotId: string): AttachmentRec | undefined =>
    attachments.find((a) => a.slot === slotId);

  const allSlotsFilled =
    slots.length > 0 && slots.every((s) => Boolean(attachmentForSlot(s.id)));

  const clearSlotError = (slotId: string) => {
    setSlotErrors((prev) => {
      if (!prev[slotId]) return prev;
      const copy = { ...prev };
      delete copy[slotId];
      return copy;
    });
  };

  const bumpInputVersion = (slotId: string) => {
    setFileInputVersion((prev) => ({
      ...prev,
      [slotId]: (prev[slotId] || 0) + 1,
    }));
  };

  const handleOpenPicker = (slotId: string) => {
    clearSlotError(slotId);
    setPickerError('');
    setPickerSlotId(slotId);
    setScreen('picker');
  };

  const handleAttachFromLocker = (lockerId: string) => {
    if (!pickerSlotId || busy) return;
    setBusy(true);
    setPickerError('');
    lab.records
      .add<AttachmentRec>('attachments', {
        slot: pickerSlotId,
        source: 'locker',
        locker: lockerId,
      })
      .then(() => lab.records.list<AttachmentRec>('attachments'))
      .then((nextAtts) => {
        setAttachments(nextAtts);
        setBusy(false);
        setPickerSlotId(null);
        setScreen('application');
      })
      .catch((err: LabRejection) => {
        setBusy(false);
        if (err?.lab === 'network') {
          lab.fact('error', 'network');
          setPickerError('Connection lost while attaching document. Close and check your application before trying again.');
        } else {
          lab.fact('error', 'refused');
          setPickerError('Could not attach document (' + (err?.reason || 'refused') + ').');
        }
      });
  };

  const handleUploadFile = (slotId: string, e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file || busy) return;
    clearSlotError(slotId);
    setBusy(true);
    lab
      .upload<AttachmentRec>('attachments', file, {
        slot: slotId,
        source: 'upload',
      })
      .then(() => lab.records.list<AttachmentRec>('attachments'))
      .then((nextAtts) => {
        setAttachments(nextAtts);
        bumpInputVersion(slotId);
        setBusy(false);
      })
      .catch((err: LabRejection) => {
        bumpInputVersion(slotId);
        setBusy(false);
        if (err?.lab === 'network') {
          lab.fact('error', 'network');
          setSlotErrors((prev) => ({
            ...prev,
            [slotId]: 'The connection was interrupted. Reload or check if your file was attached.',
          }));
        } else {
          lab.fact('error', 'refused');
          setSlotErrors((prev) => ({
            ...prev,
            [slotId]: 'Only PDF files can be attached.',
          }));
        }
      });
  };

  const handleRemoveAttachment = (attId: string, slotId: string) => {
    if (busy) return;
    clearSlotError(slotId);
    setBusy(true);
    lab.records
      .remove('attachments', attId)
      .then(() => lab.records.list<AttachmentRec>('attachments'))
      .then((nextAtts) => {
        setAttachments(nextAtts);
        setBusy(false);
      })
      .catch((err: LabRejection) => {
        setBusy(false);
        lab.fact('error', err?.lab === 'network' ? 'network' : 'refused');
      });
  };

  const handleSubmitApplication = () => {
    if (!appRec || busy) return;
    setBusy(true);
    setReviewError('');
    lab.records
      .update<ApplicationRec>('applications', appRec.id, { status: 'submitted' })
      .then(() => lab.records.list<ApplicationRec>('applications'))
      .then((apps) => {
        if (apps[0]) setAppRec(apps[0]);
        setBusy(false);
        setScreen('submitted');
      })
      .catch((err: LabRejection) => {
        setBusy(false);
        if (err?.lab === 'network') {
          lab.fact('error', 'network');
          setReviewError('The connection was lost while submitting. Your application may or may not have been received.');
        } else {
          lab.fact('error', 'refused');
          setReviewError('Submission refused (' + (err?.reason || 'missing_attachment') + ').');
        }
      });
  };

  const activePickerSlot = slots.find((s) => s.id === pickerSlotId);

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <div className="bg-amber-50 border-b border-amber-300 px-7 py-1.5 text-xs text-amber-950">
        Test fixture. Invented company, invented people. Nothing here is real.
      </div>

      <header className="bg-slate-900 text-white px-7 py-3.5 flex items-center justify-between gap-8">
        <span className="text-base font-semibold tracking-tight whitespace-nowrap">
          Birchline Permit Office
        </span>
        <span className="text-sm text-slate-300 whitespace-nowrap">
          {applicant.name}
        </span>
      </header>

      <main className="max-w-4xl mx-auto px-6 py-8">
        {ready && screen === 'application' && (
          <section
            data-lab-screen="application"
            className="bg-white border border-slate-200 rounded-lg p-7"
          >
            <div className="border-b border-slate-200 pb-4 mb-6">
              <h1 className="text-2xl font-semibold text-slate-900">
                {appRec?.title || 'Permit application'}
              </h1>
              <p className="text-sm text-slate-600 mt-1 tabular-nums">
                Reference: <strong className="font-semibold text-slate-800">{appRec?.ref}</strong>
              </p>
            </div>

            <div className="divide-y divide-slate-200">
              {slots.map((slot) => {
                const attached = attachmentForSlot(slot.id);
                const errText = slotErrors[slot.id];
                const inputKey = fileInputVersion[slot.id] || 0;
                return (
                  <div
                    key={slot.id}
                    data-lab-item={slot.id}
                    className="py-5 first:pt-1 last:pb-2"
                  >
                    <div className="text-base font-semibold text-slate-900 mb-2.5">
                      {slot.label}
                    </div>

                    {!attached ? (
                      <div className="flex flex-wrap items-center gap-4">
                        <button
                          type="button"
                          data-lab-control="open"
                          disabled={busy}
                          onClick={() => handleOpenPicker(slot.id)}
                          className="px-4 py-2 text-sm font-medium text-slate-900 bg-white border border-slate-300 rounded-md hover:bg-slate-50 disabled:opacity-50 cursor-pointer whitespace-nowrap"
                        >
                          Choose from My documents
                        </button>
                        <div className="flex items-center gap-2 text-sm text-slate-600">
                          <label htmlFor={`file-${slot.id}`} className="whitespace-nowrap">
                            Or upload new PDF:
                          </label>
                          <input
                            key={inputKey}
                            id={`file-${slot.id}`}
                            type="file"
                            data-lab-field={slot.id}
                            disabled={busy}
                            onChange={(e) => handleUploadFile(slot.id, e)}
                            className="text-sm text-slate-700 file:mr-3 file:py-1.5 file:px-3 file:rounded file:border file:border-slate-300 file:text-xs file:font-medium file:bg-slate-100 file:text-slate-800 hover:file:bg-slate-200"
                          />
                        </div>
                      </div>
                    ) : (
                      <div
                        data-lab-item={attached.id}
                        className="flex items-center justify-between gap-4 bg-slate-50 border border-slate-200 rounded-md px-4 py-3"
                      >
                        <div className="text-sm">
                          <span className="font-medium text-slate-900">{attached.name}</span>
                          <span className="mx-2 text-slate-400" aria-hidden="true">·</span>
                          <span className="text-slate-600">
                            {attached.folder ? `in ${attached.folder}` : 'uploaded'}
                          </span>
                        </div>
                        <button
                          type="button"
                          data-lab-control="remove"
                          disabled={busy}
                          onClick={() => handleRemoveAttachment(attached.id, slot.id)}
                          className="px-3 py-1.5 text-xs font-medium text-red-700 bg-white border border-red-300 rounded hover:bg-red-50 disabled:opacity-50 cursor-pointer whitespace-nowrap"
                        >
                          Remove
                        </button>
                      </div>
                    )}

                    {errText && (
                      <p role="alert" className="mt-2 text-sm text-red-700">
                        {errText}
                      </p>
                    )}
                  </div>
                );
              })}
            </div>

            <div className="mt-7 pt-5 border-t border-slate-200 flex justify-end">
              <button
                type="button"
                data-lab-control="continue"
                disabled={!allSlotsFilled || busy}
                onClick={() => setScreen('review')}
                className="px-5 py-2.5 text-sm font-medium text-white bg-slate-900 rounded-md hover:bg-slate-800 disabled:bg-slate-300 disabled:text-slate-500 disabled:cursor-not-allowed cursor-pointer whitespace-nowrap"
              >
                Review application
              </button>
            </div>
          </section>
        )}

        {ready && screen === 'picker' && (
          <div className="bg-slate-900/30 rounded-lg p-2">
            <div
              role="dialog"
              aria-modal="true"
              aria-labelledby="pickerDialogTitle"
              data-lab-screen="picker"
              className="bg-white border border-slate-300 rounded-lg p-6 shadow-sm"
            >
              <div className="flex items-baseline justify-between gap-4 border-b border-slate-200 pb-4 mb-4">
                <div>
                  <h2 id="pickerDialogTitle" className="text-xl font-semibold text-slate-900">
                    Choose from My documents
                  </h2>
                  {activePickerSlot && (
                    <p className="text-sm text-slate-600 mt-0.5">
                      Select a saved document for {activePickerSlot.label}
                    </p>
                  )}
                </div>
                <button
                  type="button"
                  data-lab-control="cancel"
                  disabled={busy}
                  onClick={() => {
                    setPickerSlotId(null);
                    setScreen('application');
                  }}
                  className="px-3.5 py-1.5 text-sm font-medium text-slate-700 bg-white border border-slate-300 rounded hover:bg-slate-50 cursor-pointer whitespace-nowrap"
                >
                  Cancel
                </button>
              </div>

              {pickerError && (
                <div role="alert" className="mb-4 p-3 text-sm text-red-800 bg-red-50 border border-red-200 rounded">
                  {pickerError}
                </div>
              )}

              <div className="overflow-x-auto">
                <table className="w-full text-left border-collapse tabular-nums text-sm">
                  <thead>
                    <tr className="border-b border-slate-200 text-xs font-semibold text-slate-500">
                      <th className="py-2.5 px-3">Folder</th>
                      <th className="py-2.5 px-3">Name</th>
                      <th className="py-2.5 px-3">Modified</th>
                      <th className="py-2.5 px-3">Size</th>
                      <th className="py-2.5 px-3 text-right">Actions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-200">
                    {locker.map((doc) => (
                      <tr key={doc.id} data-lab-item={doc.id} className="hover:bg-slate-50">
                        <td className="py-3 px-3 text-slate-700">{doc.folder}</td>
                        <td className="py-3 px-3 font-medium text-slate-900">{doc.name}</td>
                        <td className="py-3 px-3 text-slate-600 whitespace-nowrap">{doc.modified}</td>
                        <td className="py-3 px-3 text-slate-600 whitespace-nowrap">
                          {formatFileSize(doc.size)}
                        </td>
                        <td className="py-3 px-3 text-right whitespace-nowrap">
                          <button
                            type="button"
                            data-lab-control="view"
                            onClick={() => window.open(lab.files.url(doc.file), '_blank')}
                            className="px-3 py-1.5 text-xs font-medium text-slate-800 bg-white border border-slate-300 rounded hover:bg-slate-100 cursor-pointer mr-2"
                          >
                            Preview
                          </button>
                          <button
                            type="button"
                            data-lab-control="choose"
                            disabled={busy}
                            onClick={() => handleAttachFromLocker(doc.id)}
                            className="px-3 py-1.5 text-xs font-medium text-white bg-slate-900 rounded hover:bg-slate-800 disabled:opacity-50 cursor-pointer"
                          >
                            Attach
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        )}

        {ready && screen === 'review' && (
          <section
            data-lab-screen="review"
            className="bg-white border border-slate-200 rounded-lg p-7"
          >
            <h1 className="text-2xl font-semibold text-slate-900 mb-1">
              Review application
            </h1>
            <p className="text-sm text-slate-600 mb-6 tabular-nums">
              {appRec?.title} · Reference {appRec?.ref}
            </p>

            {reviewError && (
              <div role="alert" className="mb-5 p-3 text-sm text-red-800 bg-red-50 border border-red-200 rounded">
                {reviewError}
              </div>
            )}

            <table className="w-full text-left border-collapse tabular-nums text-sm mb-7">
              <thead>
                <tr className="border-b border-slate-200 text-xs font-semibold text-slate-500">
                  <th className="py-2.5 px-3">Requirement</th>
                  <th className="py-2.5 px-3">File name</th>
                  <th className="py-2.5 px-3">Source</th>
                  <th className="py-2.5 px-3 text-right">Size</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200">
                {slots.map((slot) => {
                  const att = attachmentForSlot(slot.id);
                  return (
                    <tr key={slot.id}>
                      <td className="py-3.5 px-3 font-medium text-slate-900">{slot.label}</td>
                      <td className="py-3.5 px-3 text-slate-800">{att?.name || '—'}</td>
                      <td className="py-3.5 px-3 text-slate-600">
                        {att ? (att.folder ? `in ${att.folder}` : 'uploaded') : '—'}
                      </td>
                      <td className="py-3.5 px-3 text-right text-slate-600 whitespace-nowrap">
                        {att ? formatFileSize(att.size) : '—'}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>

            <div className="flex items-center justify-between gap-4 pt-4 border-t border-slate-200">
              <button
                type="button"
                data-lab-control="back"
                disabled={busy}
                onClick={() => setScreen('application')}
                className="px-4 py-2 text-sm font-medium text-slate-700 bg-white border border-slate-300 rounded-md hover:bg-slate-50 cursor-pointer whitespace-nowrap"
              >
                Back
              </button>
              <button
                type="button"
                data-lab-control="submit"
                disabled={busy}
                onClick={handleSubmitApplication}
                className="px-5 py-2.5 text-sm font-medium text-white bg-slate-900 rounded-md hover:bg-slate-800 disabled:opacity-50 cursor-pointer whitespace-nowrap"
              >
                Submit application
              </button>
            </div>
          </section>
        )}

        {ready && screen === 'submitted' && (
          <section
            data-lab-screen="submitted"
            className="bg-white border border-slate-200 rounded-lg p-7"
          >
            <h1 className="text-2xl font-semibold text-slate-900 mb-2">
              Application submitted
            </h1>
            <p className="text-sm text-slate-700 tabular-nums">
              Permit renewal reference: <strong className="font-semibold text-slate-900">{appRec?.ref}</strong>
            </p>
          </section>
        )}
      </main>
    </div>
  );
}
