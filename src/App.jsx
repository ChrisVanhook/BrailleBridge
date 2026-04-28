import { useState } from 'react';

const WINDOW_SIZE = 20;

const BRAILLE_MAP = {
  a: [1],
  b: [1, 2],
  c: [1, 4],
  d: [1, 4, 5],
  e: [1, 5],
  f: [1, 2, 4],
  g: [1, 2, 4, 5],
  h: [1, 2, 5],
  i: [2, 4],
  j: [2, 4, 5],
  k: [1, 3],
  l: [1, 2, 3],
  m: [1, 3, 4],
  n: [1, 3, 4, 5],
  o: [1, 3, 5],
  p: [1, 2, 3, 4],
  q: [1, 2, 3, 4, 5],
  r: [1, 2, 3, 5],
  s: [2, 3, 4],
  t: [2, 3, 4, 5],
  u: [1, 3, 6],
  v: [1, 2, 3, 6],
  w: [2, 4, 5, 6],
  x: [1, 3, 4, 6],
  y: [1, 3, 4, 5, 6],
  z: [1, 3, 5, 6],
  ' ': [],
  ',': [2],
  ';': [2, 3],
  ':': [2, 5],
  '.': [2, 5, 6],
  '!': [2, 3, 5],
  '?': [2, 3, 6],
  '-': [3, 6],
  "'": [3],
  '"': [5, 6],
  '/': [3, 4],
  '@': [4, 5],
  '#': [3, 4, 5, 6],
};

const NUMBER_SIGN = [3, 4, 5, 6];
const CAPITAL_SIGN = [6];
const DIGIT_MAP = {
  '1': 'a',
  '2': 'b',
  '3': 'c',
  '4': 'd',
  '5': 'e',
  '6': 'f',
  '7': 'g',
  '8': 'h',
  '9': 'i',
  '0': 'j',
};

function translateToCells(input) {
  const cells = [];

  for (const char of input) {
    if (/\d/.test(char)) {
      cells.push({ symbol: '#', dots: NUMBER_SIGN, label: 'number sign' });
      cells.push({
        symbol: char,
        dots: BRAILLE_MAP[DIGIT_MAP[char]],
        label: `digit ${char}`,
      });
      continue;
    }

    const isUppercase = char >= 'A' && char <= 'Z';
    const normalized = char.toLowerCase();
    const dots = BRAILLE_MAP[normalized];

    if (isUppercase) {
      cells.push({ symbol: '^', dots: CAPITAL_SIGN, label: 'capital sign' });
    }

    if (dots) {
      cells.push({ symbol: char, dots, label: char === ' ' ? 'space' : char });
    } else {
      cells.push({ symbol: '.', dots: [], label: `unsupported: ${char}` });
    }
  }

  return cells;
}

function BrailleCell({ cell, index }) {
  const activeDots = new Set(cell?.dots ?? []);

  return (
    <article className="braille-cell" aria-label={`Braille cell ${index + 1}: ${cell?.label ?? 'empty'}`}>
      <div className="cell-meta">
        <span>Cell {index + 1}</span>
        <strong>{cell?.symbol ?? '\u00A0'}</strong>
      </div>
      <div className="dot-grid" aria-hidden="true">
        {[1, 2, 3, 4, 5, 6].map((dot) => (
          <span
            key={dot}
            className={`dot ${activeDots.has(dot) ? 'dot-active' : ''}`}
          />
        ))}
      </div>
    </article>
  );
}

export default function App() {
  const [input, setInput] = useState('Braille');
  const [windowIndex, setWindowIndex] = useState(0);
  const translatedCells = translateToCells(input);
  const totalWindows = Math.max(Math.ceil(translatedCells.length / WINDOW_SIZE), 1);
  const currentWindow = Math.min(windowIndex, totalWindows - 1);
  const start = currentWindow * WINDOW_SIZE;
  const end = start + WINDOW_SIZE;
  const visibleCells = Array.from({ length: WINDOW_SIZE }, (_, index) => translatedCells[start + index] ?? null);
  const hiddenCount = Math.max(translatedCells.length - end, 0);
  const hasPrevious = currentWindow > 0;
  const hasNext = currentWindow < totalWindows - 1;

  return (
    <main className="app-shell">
      <section className="hero-card">
        <div className="hero-copy">
          <p className="eyebrow">Frontend Simulator</p>
          <h1>Tactile Braille Display</h1>
          <p className="intro">
            Enter text and preview how the first eight braille cells would be raised on a tactile display.
          </p>
        </div>

        <label className="input-card">
          <span>Input text</span>
          <input
            type="text"
            value={input}
            placeholder="Type text to translate into braille"
            onChange={(event) => {
              setInput(event.target.value);
              setWindowIndex(0);
            }}
          />
        </label>

        <div className="status-row">
          <div>
            <span className="status-label">Visible cells</span>
            <strong>{WINDOW_SIZE}-cell window</strong>
          </div>
          <div>
            <span className="status-label">Translation status</span>
            <strong>{hiddenCount > 0 ? `${hiddenCount} additional cells hidden` : 'All cells shown'}</strong>
          </div>
        </div>
      </section>

      <section className="display-panel" aria-label="Braille display preview">
        <div className="panel-header">
          <div>
            <p className="eyebrow">Live Output</p>
            <h2>Twenty tactile cells</h2>
          </div>
          <div className="panel-controls">
            <p className="panel-note">Letters, spaces, common punctuation, capitals, and digits are supported.</p>
            <div className="window-controls" aria-label="Braille window navigation">
              <button type="button" onClick={() => setWindowIndex((value) => Math.max(value - 1, 0))} disabled={!hasPrevious}>
                Previous
              </button>
              <span>
                Window {currentWindow + 1} of {totalWindows}
              </span>
              <button type="button" onClick={() => setWindowIndex((value) => Math.min(value + 1, totalWindows - 1))} disabled={!hasNext}>
                Next
              </button>
            </div>
          </div>
        </div>

        <div className="cell-strip" aria-live="polite">
          {visibleCells.map((cell, index) => (
            <BrailleCell key={`${cell?.label ?? 'empty'}-${start + index}`} cell={cell} index={start + index} />
          ))}
        </div>
      </section>
    </main>
  );
}
