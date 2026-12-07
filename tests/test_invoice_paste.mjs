import assert from 'node:assert/strict';
import test from 'node:test';
import mount from '../ui/invoice_paste.mjs';

test('paste routes images through uploader, preserves text paste, and cleans up listener', () => {
  let handler;
  let changes = 0;
  let prevented = 0;
  const status = { textContent: '' };
  const input = { dispatchEvent: event => { assert.equal(event.type, 'change'); changes++; } };
  globalThis.document = {
    querySelector: () => input,
    addEventListener: (type, fn) => { assert.equal(type, 'paste'); handler = fn; },
    removeEventListener: (type, fn) => { assert.equal(fn, handler); handler = null; },
  };
  globalThis.DataTransfer = class {
    files = [];
    items = { add: file => this.files.push(file) };
  };
  const cleanup = mount({ parentElement: { querySelector: () => status } });
  const paste = items => handler({ clipboardData: { items }, preventDefault: () => prevented++ });
  paste([{ kind: 'string', type: 'text/plain' }]);
  assert.equal(prevented, 0);
  const file = { size: 100, name: 'image.png' };
  paste([{ kind: 'file', type: 'image/png', getAsFile: () => file }]);
  assert.deepEqual(input.files, [file]);
  assert.equal(changes, 1);
  assert.equal(prevented, 1);
  paste([{ kind: 'file', type: 'image/png', getAsFile: () => ({ size: 21 * 1024 * 1024 }) }]);
  assert.equal(changes, 1);
  assert.match(status.textContent, /20 MB/);
  input.disabled = true;
  paste([{ kind: 'file', type: 'image/png', getAsFile: () => file }]);
  assert.equal(changes, 1);
  cleanup();
  assert.equal(handler, null);
  delete globalThis.document;
  delete globalThis.DataTransfer;
});
