import {test} from 'node:test';
import assert from 'node:assert/strict';
import {createMemoryFolders} from './memory-folders.mjs';

test('0.50.0: a due folder is listed two levels deep, the broker plans, each planned file is read through the document reader', async () => {
  const calls = [], reads = [];
  const listing = {
    'FOLDERaaaaaaaa': [{id: 'SUBbbbbbbbbbbb', name: 'Letters', mimeType: 'application/vnd.google-apps.folder'}, {id: 'DOCcccccccccc1', name: 'Memo', mimeType: 'application/pdf', modifiedTime: '2026-11-01T10:00:00Z'}],
    'SUBbbbbbbbbbbb': [{id: 'DOCcccccccccc2', name: 'Letter', mimeType: 'application/vnd.google-apps.document', modifiedTime: '2026-11-02T10:00:00Z'},
      {id: 'SUBdeeeeeeeeee', name: 'Deeper', mimeType: 'application/vnd.google-apps.folder'}],
    'SUBdeeeeeeeeee': [{id: 'DOCcccccccccc3', name: 'Too deep', mimeType: 'application/pdf'}],
  };
  const run = async args => JSON.stringify(listing[args[3]] || []);
  const call = async (action, a) => {
    calls.push([action, a]);
    if (action === 'memory_folders_due') return {folders: [{folder_id: 'FOLDERaaaaaaaa', name: 'Lease'}], depth: 2, budget: 40};
    if (action === 'memory_folder_plan') return {read: a.files.filter(f => f.id !== 'DOCcccccccccc1').map(f => ({id: f.id})), skipped: {unchanged: 1}};
    return {ok: true};
  };
  const reader = {drive: async a => { reads.push(a); return {status: 'file_read'}; }};
  const mf = createMemoryFolders({call, run, reader, timers: false});
  const r = await mf.pass();
  assert.deepEqual(r, {folders: 1, read: 1, errors: 0});
  const plan = calls.find(c => c[0] === 'memory_folder_plan')[1];
  assert.deepEqual(plan.files.map(f => f.id).sort(), ['DOCcccccccccc1', 'DOCcccccccccc2'], 'two levels: the folder and one level of subfolders');
  assert.deepEqual(reads, [{file_id: 'DOCcccccccccc2', folder: 'FOLDERaaaaaaaa'}]);
  assert.deepEqual(calls.find(c => c[0] === 'memory_folder_done')[1], {folder: 'FOLDERaaaaaaaa', seen: 2, read: 1, error: ''});
});

test('0.50.0: a folder that cannot be listed is reported, nothing is read', async () => {
  const calls = [];
  const call = async (action, a) => { calls.push([action, a]); return action === 'memory_folders_due' ? {folders: [{folder_id: 'FOLDERaaaaaaaa'}], depth: 2} : {}; };
  const mf = createMemoryFolders({call, run: async () => { throw new Error('gog: not signed in'); }, reader: {drive: async () => assert.fail('no read')}, timers: false});
  const r = await mf.pass();
  assert.equal(r.errors, 1);
  assert.match(calls.find(c => c[0] === 'memory_folder_done')[1].error, /not signed in/);
});
