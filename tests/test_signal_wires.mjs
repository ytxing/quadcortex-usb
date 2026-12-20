import assert from 'node:assert/strict';
import test from 'node:test';
import { buildSignalWires, measureWireRows } from '../web/src/signalWires.ts';

// Matches the 4-row grid: ports + 8 equal columns, measured relative to board.
function makeRows(width = 1000, rowHeight = 84, gap = 7) {
  const left = 150;
  const trackWidth = width - left - 150;
  const columnWidth = trackWidth / 8;
  const rows = [];
  for (let row = 0; row < 4; row += 1) {
    const top = 10 + row * (rowHeight + gap);
    const bottom = top + rowHeight;
    const railY = (top + bottom) / 2;
    rows.push({
      top,
      bottom,
      cells: Array.from({ length: 8 }, (_, column) => ({
        x: left + columnWidth * (column + 0.5),
      })),
      inputJack: { x: 20, y: railY },
      outputJack: { x: width - 20, y: railY },
    });
  }
  return rows;
}

function route(overrides = {}) {
  return { split_start: null, split_end: null, incoming_from: [], ...overrides };
}

function numbers(text) {
  return (text.match(/-?\d+(?:\.\d+)?/g) ?? []).map(Number);
}

function round(value) {
  return Math.round(value * 100) / 100;
}

test('measureWireRows ignores the active row rail and measures exactly eight cells', () => {
  const boardLeft = 100;
  const boardTop = 50;
  const rect = (left, top, width, height) => ({
    left, top, width, height, right: left + width, bottom: top + height,
  });
  const selectors = [];
  const cellRects = Array.from({ length: 8 }, (_, column) => (
    rect(boardLeft + 200 + column * 80 - 10, boardTop + 60, 20, 60)
  ));

  function makeRow(rowIndex) {
    const rowTop = boardTop + 30 + rowIndex * 120;
    const rail = { getBoundingClientRect: () => rect(boardLeft + 0, rowTop + 30, 20, 60) };
    const cells = cellRects.map((cellRect) => ({ getBoundingClientRect: () => cellRect }));
    const slots = {
      getBoundingClientRect: () => rect(boardLeft + 180, rowTop, 760, 64),
      querySelectorAll(selector) {
        selectors.push(selector);
        assert.equal(selector, ':scope > .block-card, :scope > .slot-empty');
        return cells;
      },
      get children() {
        throw new Error('measureWireRows must not iterate slots.children (rail is not a column)');
      },
      // Simulated DOM order: the active row's rail is the first child.
      rawChildren: [rail, ...cells],
    };
    const inputJack = { getBoundingClientRect: () => rect(boardLeft + 10, rowTop + 22, 18, 18) };
    const outputJack = { getBoundingClientRect: () => rect(boardLeft + 952, rowTop + 22, 18, 18) };
    return {
      querySelector(selector) {
        if (selector === '.slots') return slots;
        if (selector === '.port-in .port-jack') return inputJack;
        if (selector === '.port-out .port-jack') return outputJack;
        return null;
      },
      getBoundingClientRect: () => rect(boardLeft, rowTop, 1000, 64),
    };
  }

  const fakeBoard = {
    getBoundingClientRect: () => rect(boardLeft, boardTop, 1000, 500),
    querySelectorAll(selector) {
      assert.equal(selector, ':scope > .chain-row-wrap');
      return [0, 1, 2, 3].map(makeRow);
    },
  };

  const measured = measureWireRows(fakeBoard);
  assert.equal(measured.length, 4);
  assert.equal(measured[0].cells.length, 8);
  assert.equal(measured[0].cells[0].x, 200);
  assert.equal(measured[0].cells[7].x, 760);
  assert.equal(measured[0].top, 30);
  assert.equal(measured[0].bottom, 94);
  assert.equal(measured[0].inputJack.x, 19);
  assert.equal(measured[0].outputJack.x, 961);
  assert.equal(selectors.length, 4);
  assert.ok(selectors.every((selector) => selector.includes(':scope > .block-card, :scope > .slot-empty')));
});

test('no split points or incoming routes produce no wires', () => {
  const rows = makeRows();
  const geometry = buildSignalWires(rows, [route(), route(), route(), route()], 1000, 500);
  assert.equal(geometry.paths.length, 0);
  assert.equal(geometry.dots.length, 0);
  assert.equal(geometry.arrows.length, 0);
  assert.equal(geometry.width, 1000);
  assert.equal(geometry.height, 500);
});

test('branch wire drops from upper rail centre to lower rail centre and rises at mix column', () => {
  const rows = makeRows();
  const routing = [route({ split_start: 2, split_end: 5 }), route(), route(), route()];
  const geometry = buildSignalWires(rows, routing, 1000, 500);
  assert.equal(geometry.paths.length, 1, 'no extra parallel upper lane');
  const branch = geometry.paths[0];
  assert.equal(branch.tone, 'branch');

  const upperRailY = (rows[0].top + rows[0].bottom) / 2;
  const lowerRailY = (rows[1].top + rows[1].bottom) / 2;
  const splitX = round(rows[0].cells[2].x);
  const mixX = round(rows[0].cells[5].x);
  const values = numbers(branch.d);

  // Starts on the upper row's signal rail at the split column.
  assert.deepEqual(values.slice(0, 2), [splitX, upperRailY]);
  // Ends on the upper row's signal rail at the mix column.
  assert.deepEqual(values.slice(-2), [mixX, upperRailY]);
  // Vertical drop goes through the split slot to the lower rail centre.
  assert.ok(values.some((value, index) => index % 2 === 0 && Math.abs(value - splitX) < 0.05));
  assert.ok(values.includes(lowerRailY));
  // Horizontal run stays on the lower row rail between split and mix.
  const ysAtLowerRail = values.filter((value, index) => index % 2 === 1 && Math.abs(value - lowerRailY) < 0.01);
  assert.ok(ysAtLowerRail.length >= 2);
  const xsOnLowerRail = values.filter((value, index) => index % 2 === 0 && value >= splitX - 0.05 && value <= mixX + 0.05);
  assert.ok(xsOnLowerRail.includes(splitX));
  assert.ok(xsOnLowerRail.includes(mixX));

  // Flow arrows: down at split, right along the lower branch, up at mix.
  assert.equal(geometry.arrows.length, 3);
  assert.ok(geometry.arrows.every((arrow) => arrow.tone === 'branch'));
  const down = geometry.arrows[0].points.split(' ').map(Number);
  const up = geometry.arrows[1].points.split(' ').map(Number);
  const right = geometry.arrows[2].points.split(' ').map(Number);
  assert.ok(down[1] < down[3], 'first arrow points down');
  assert.ok(up[1] > up[3], 'second arrow points up');
  assert.ok(right[0] < right[2], 'third arrow points right on lower rail');
  assert.ok(Math.abs(right[3] - lowerRailY) < 0.01);
  assert.deepEqual(geometry.dots, [
    { x: round(rows[0].cells[2].x), y: upperRailY, tone: 'branch' },
    { x: round(rows[0].cells[5].x), y: upperRailY, tone: 'branch' },
  ]);
});

test('branch columns follow rendered cell geometry and both row pairs work', () => {
  const rows = makeRows();
  const routing = [route(), route(), route({ split_start: 1, split_end: 6 }), route()];
  const geometry = buildSignalWires(rows, routing, 1000, 500);
  assert.equal(geometry.paths.length, 1);
  const upperRailY = (rows[2].top + rows[2].bottom) / 2;
  const lowerRailY = (rows[3].top + rows[3].bottom) / 2;
  const values = numbers(geometry.paths[0].d);
  assert.deepEqual(values.slice(0, 2), [round(rows[2].cells[1].x), upperRailY]);
  assert.deepEqual(values.slice(-2), [round(rows[2].cells[6].x), upperRailY]);
  assert.ok(values.includes(lowerRailY));

  const rowsWide = makeRows(1400);
  const wide = buildSignalWires(rowsWide, routing, 1400, 500);
  assert.notEqual(geometry.paths[0].d, wide.paths[0].d);
  assert.notEqual(rowsWide[2].cells[1].x, rows[2].cells[1].x);
});

test('split and mix in the same column draw a straight vertical branch with a flow arrow', () => {
  const rows = makeRows();
  const routing = [route({ split_start: 4, split_end: 4 }), route(), route(), route()];
  const geometry = buildSignalWires(rows, routing, 1000, 500);
  assert.equal(geometry.paths.length, 1);
  assert.equal(geometry.arrows.length, 1);
  const upperRailY = (rows[0].top + rows[0].bottom) / 2;
  const lowerRailY = (rows[1].top + rows[1].bottom) / 2;
  const values = numbers(geometry.paths[0].d);
  assert.deepEqual(values, [round(rows[0].cells[4].x), upperRailY, round(rows[1].cells[4].x), lowerRailY]);
});

test('partial, backwards and out-of-range split points are tolerated', () => {
  const rows = makeRows();
  const onlyMix = [route({ split_end: 5 }), route(), route(), route()];
  const mixGeometry = buildSignalWires(rows, onlyMix, 1000, 500);
  assert.equal(mixGeometry.paths.length, 1);
  assert.deepEqual(numbers(mixGeometry.paths[0].d).slice(0, 2), [
    round(rows[0].cells[0].x),
    (rows[0].top + rows[0].bottom) / 2,
  ]);

  const invalid = [route({ split_start: 12, split_end: -1 }), route(), route(), route()];
  assert.equal(buildSignalWires(rows, invalid, 1000, 500).paths.length, 0);

  const backwards = [route({ split_start: 6, split_end: 2 }), route(), route(), route()];
  const backwardsGeometry = buildSignalWires(rows, backwards, 1000, 500);
  assert.equal(backwardsGeometry.paths.length, 1);
  assert.equal(backwardsGeometry.arrows.length, 1); // same column after clamping
});

test('Next Row incoming route uses a dedicated outer wire between real output and input jacks', () => {
  const rows = makeRows();
  const routing = [
    route(),
    route(),
    route({ incoming_from: [0] }),
    route(),
  ];
  const geometry = buildSignalWires(rows, routing, 1000, 500);
  assert.equal(geometry.paths.length, 1);
  const feed = geometry.paths[0];
  assert.equal(feed.tone, 'feed');
  const values = numbers(feed.d);
  const source = rows[0].outputJack;
  const target = rows[2].inputJack;
  assert.deepEqual(values.slice(0, 2), [source.x, source.y]);
  assert.deepEqual(values.slice(-2), [target.x, target.y]);
  // Route travels outside the port columns and below all rows before entering input.
  assert.ok(values.includes(995));
  assert.ok(values.includes(495));
  assert.ok(values.includes(5));
  assert.ok(Math.max(...values) <= 1000);
  assert.deepEqual(geometry.dots, [
    { x: source.x, y: source.y, tone: 'feed' },
    { x: target.x, y: target.y, tone: 'feed' },
  ]);
  assert.ok(geometry.arrows.length >= 2);
  assert.ok(geometry.arrows.every((arrow) => arrow.tone === 'feed'));
});
