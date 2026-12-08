// Verify a board page without a browser: run the page's own script against a
// tiny DOM stub and let *the page* decide whether it passes.
//
//   node tools/board_check.js docs/parity-board.html
//   node tools/board_check.js docs/OUTSIDER-BOARD.html
//
// The two boards come from different generators and put their verdict in
// different elements (#sc on the parity board, #verdict on the reader's board).
// So the page, not this script, names the element: whichever node the page's
// own script fills with a line starting "SELF-CHECK" is the verdict. Exactly
// one such element -- two would mean two checks and neither authoritative.
//
// Exit codes (docs/EXIT-CODES.md: 0 only when the check ran and passed)
//   0  the page's own self-check says PASS (row counts agree when it publishes them)
//   1  the page ran its check and the check said the page is wrong
//   2  the page rendered the wrong number of rows for its snapshot
//   3  the page references something outside itself
//   4  the page carries no snapshot block or no script to run
//   5  the page has no verdict element: it does not self-check at all
const fs = require('fs');
const html = fs.readFileSync(process.argv[2], 'utf8');

if (/https?:\/\//.test(html)) {
  console.error('FAIL the board must not reference anything outside the file');
  process.exit(3);
}

const snapJson = html.match(/<script id="snap"[^>]*>([\s\S]*?)<\/script>/);
const jsSrc = html.match(/<script>\s*\n([\s\S]*?)<\/script>/);
if (!snapJson || !jsSrc) {
  console.error('FAIL the board is missing its snapshot block or its script');
  process.exit(4);
}

const nodes = { snap: { id: 'snap', textContent: snapJson[1], innerHTML: '', style: {} } };
const mk = (id) => (nodes[id] = nodes[id] || { id, textContent: '', innerHTML: '', style: {} });
const document = { getElementById: (id) => mk(id) };
const consoleStub = { log: () => {}, error: () => {} };

const fn = new Function('document', 'console', 'JSON', 'Math', 'window', jsSrc[1]);
fn(document, consoleStub, JSON, Math, {});

const linesOf = (t) => String(t).split('\n').filter((l) => l.trim().startsWith('SELF-CHECK'));
const verdicts = Object.keys(nodes)
  .filter((k) => k !== 'snap' && linesOf(nodes[k].textContent).length > 0)
  .map((k) => ({ id: k, text: linesOf(nodes[k].textContent).join('\n') }));
if (verdicts.length !== 1) {
  console.error('FAIL expected one element filled with a SELF-CHECK verdict, found ' + verdicts.length);
  process.exit(5);
}
const verdict = verdicts[0];
process.stdout.write(verdict.text + '\n');
if (!/SELF-CHECK PASS/.test(verdict.text)) {
  console.error('FAIL the page reported a failing self-check');
  process.exit(1);
}

const snap = JSON.parse(snapJson[1]);
if (typeof snap.summary_repos === 'number') {
  const rows = Object.keys(nodes)
    .map((k) => (nodes[k].innerHTML.match(/<tr/g) || []).length)
    .reduce((a, b) => a + b, 0);
  if (rows !== snap.summary_repos + 1) {
    console.error('FAIL rendered ' + rows + ' rows, expected ' + (snap.summary_repos + 1));
    process.exit(2);
  }
  console.log('rows=' + rows);
}
console.log('verdict=' + verdict.id);
