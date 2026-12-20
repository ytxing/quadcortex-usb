/**
 * Geometry for split/merge branch wires and Next Row feed wires.
 *
 * Coordinates are board-local CSS pixels measured from the rendered grid at
 * layout time, so the wires follow the actual cell, rail and jack geometry and
 * viewport width. The helper is pure so the same routing can be checked in
 * unit tests.
 */

export type WireTone = 'branch' | 'feed';

export interface WireCell {
  /** Horizontal centre of the rendered cell, relative to the chain board. */
  x: number;
}

export interface WirePoint {
  x: number;
  y: number;
}

export interface WireRow {
  /** Top/bottom of the row's slot track (cards live inside it), board-local. */
  top: number;
  bottom: number;
  cells: WireCell[];
  inputJack: WirePoint | null;
  outputJack: WirePoint | null;
}

export interface SplitRouting {
  split_start: number | null;
  split_end: number | null;
  incoming_from?: number[] | null;
}

export interface WirePath {
  d: string;
  tone: WireTone;
}

export interface WireDot {
  x: number;
  y: number;
  tone: WireTone;
}

export interface WireArrow {
  points: string;
  tone: WireTone;
}

export interface SignalWireGeometry {
  width: number;
  height: number;
  paths: WirePath[];
  dots: WireDot[];
  arrows: WireArrow[];
}

export const EMPTY_WIRE_GEOMETRY: SignalWireGeometry = {
  width: 0,
  height: 0,
  paths: [],
  dots: [],
  arrows: [],
};

interface Point {
  x: number;
  y: number;
}

function validColumn(value: unknown): value is number {
  return typeof value === 'number' && Number.isInteger(value) && value >= 0 && value <= 7;
}

function formatPoint(value: number): string {
  return String(Math.round(value * 100) / 100);
}

function roundedPolyline(points: Point[], requestedRadius: number): string {
  if (points.length < 2) return '';
  let d = `M ${formatPoint(points[0].x)} ${formatPoint(points[0].y)}`;
  for (let index = 1; index < points.length - 1; index += 1) {
    const previous = points[index - 1];
    const current = points[index];
    const next = points[index + 1];
    const inX = current.x - previous.x;
    const inY = current.y - previous.y;
    const outX = next.x - current.x;
    const outY = next.y - current.y;
    const inLength = Math.hypot(inX, inY);
    const outLength = Math.hypot(outX, outY);
    if (inLength < 0.01 || outLength < 0.01) {
      d += ` L ${formatPoint(current.x)} ${formatPoint(current.y)}`;
      continue;
    }
    const radius = Math.min(requestedRadius, inLength / 2, outLength / 2);
    const before = {
      x: current.x - (inX / inLength) * radius,
      y: current.y - (inY / inLength) * radius,
    };
    const after = {
      x: current.x + (outX / outLength) * radius,
      y: current.y + (outY / outLength) * radius,
    };
    d += ` L ${formatPoint(before.x)} ${formatPoint(before.y)}`;
    d += ` Q ${formatPoint(current.x)} ${formatPoint(current.y)} ${formatPoint(after.x)} ${formatPoint(after.y)}`;
  }
  const last = points[points.length - 1];
  d += ` L ${formatPoint(last.x)} ${formatPoint(last.y)}`;
  return d;
}

function arrowPoints(x: number, y: number, direction: 'right' | 'down' | 'up'): string {
  const long = 3.4;
  const short = 2.1;
  if (direction === 'right') {
    return `${formatPoint(x - long)} ${formatPoint(y - short)} ${formatPoint(x + long * 0.8)} ${formatPoint(y)} ${formatPoint(x - long)} ${formatPoint(y + short)}`;
  }
  const sign = direction === 'down' ? 1 : -1;
  return `${formatPoint(x - short)} ${formatPoint(y - sign * long)} ${formatPoint(x)} ${formatPoint(y + sign * long * 0.8)} ${formatPoint(x + short)} ${formatPoint(y - sign * long)}`;
}

/**
 * Measure the rendered grid rows. Only real grid cells count: the active row's
 * `.rail` is an absolutely positioned overlay and must never become column 0.
 */
export function measureWireRows(board: HTMLElement): WireRow[] {
  const boardRect = board.getBoundingClientRect();
  return Array.from(board.querySelectorAll<HTMLElement>(':scope > .chain-row-wrap')).map((row) => {
    const slots = row.querySelector<HTMLElement>('.slots');
    const trackRect = slots?.getBoundingClientRect() ?? row.getBoundingClientRect();
    const cellElements = slots
      ? Array.from(slots.querySelectorAll<HTMLElement>(':scope > .block-card, :scope > .slot-empty'))
      : [];
    const cells = cellElements.map((cell) => {
      const rect = cell.getBoundingClientRect();
      return { x: rect.left - boardRect.left + rect.width / 2 };
    });
    const jack = (selector: string): WirePoint | null => {
      const element = row.querySelector<HTMLElement>(selector);
      if (!element) return null;
      const rect = element.getBoundingClientRect();
      return {
        x: rect.left - boardRect.left + rect.width / 2,
        y: rect.top - boardRect.top + rect.height / 2,
      };
    };
    return {
      top: trackRect.top - boardRect.top,
      bottom: trackRect.bottom - boardRect.top,
      cells,
      inputJack: jack('.port-in .port-jack'),
      outputJack: jack('.port-out .port-jack'),
    };
  });
}

/**
 * Build real-signal-path wires:
 * - Split/branch: from the upper row's signal rail centre at the split column,
 *   down through the split slot to the lower row's rail centre, across only the
 *   split..mix range (behind module cards), then up through the mix slot to the
 *   upper row's rail centre. No extra parallel upper lane is drawn because the
 *   upper row already has its own series rail.
 * - Next Row feeds: from the source row's real output jack, around the outside
 *   of the grid, into the target row's real input jack.
 */
export function buildSignalWires(
  rows: WireRow[],
  routing: SplitRouting[],
  width = 0,
  height = 0,
): SignalWireGeometry {
  const paths: WirePath[] = [];
  const dots: WireDot[] = [];
  const arrows: WireArrow[] = [];

  for (const upperIndex of [0, 2]) {
    const lowerIndex = upperIndex + 1;
    const upper = rows[upperIndex];
    const lower = rows[lowerIndex];
    const route = routing[upperIndex];
    if (!upper || !lower || !route) continue;

    const startRaw = validColumn(route.split_start) ? route.split_start : null;
    const endRaw = validColumn(route.split_end) ? route.split_end : null;
    if (startRaw === null && endRaw === null) continue;

    const splitColumn = startRaw ?? 0;
    const mixColumn = Math.max(splitColumn, endRaw ?? splitColumn);
    const splitUpperX = upper.cells[splitColumn]?.x;
    const splitLowerX = lower.cells[splitColumn]?.x;
    const mixUpperX = upper.cells[mixColumn]?.x;
    const mixLowerX = lower.cells[mixColumn]?.x;
    if (![splitUpperX, splitLowerX, mixUpperX, mixLowerX].every(Number.isFinite)) continue;

    const upperRailY = (upper.top + upper.bottom) / 2;
    const lowerRailY = (lower.top + lower.bottom) / 2;
    if (!(lowerRailY - upperRailY > 4)) continue;

    if (Math.abs(mixUpperX - splitUpperX) < 1) {
      // Splitter and mixer share a column: straight drop to the lower rail.
      paths.push({
        d: roundedPolyline([
          { x: splitUpperX, y: upperRailY },
          { x: splitLowerX, y: lowerRailY },
        ], 6),
        tone: 'branch',
      });
      dots.push({ x: splitUpperX, y: upperRailY, tone: 'branch' });
      dots.push({ x: splitLowerX, y: lowerRailY, tone: 'branch' });
      if (lowerRailY - upperRailY >= 22) {
        arrows.push({
          points: arrowPoints(splitUpperX, (upperRailY + lowerRailY) / 2, 'down'),
          tone: 'branch',
        });
      }
      continue;
    }

    const radius = Math.min(9, Math.abs(mixUpperX - splitUpperX) / 2);
    paths.push({
      d: roundedPolyline([
        { x: splitUpperX, y: upperRailY },
        { x: splitUpperX, y: lowerRailY },
        { x: mixUpperX, y: lowerRailY },
        { x: mixUpperX, y: upperRailY },
      ], radius),
      tone: 'branch',
    });
    dots.push({ x: splitUpperX, y: upperRailY, tone: 'branch' });
    dots.push({ x: mixUpperX, y: upperRailY, tone: 'branch' });

    if (lowerRailY - upperRailY >= 22) {
      arrows.push({
        points: arrowPoints(splitUpperX, (upperRailY + lowerRailY) / 2, 'down'),
        tone: 'branch',
      });
      arrows.push({
        points: arrowPoints(mixUpperX, (upperRailY + lowerRailY) / 2, 'up'),
        tone: 'branch',
      });
    }
    if (Math.abs(mixUpperX - splitUpperX) >= 26) {
      arrows.push({
        points: arrowPoints((splitUpperX + mixUpperX) / 2, lowerRailY, 'right'),
        tone: 'branch',
      });
    }
  }

  let feedIndex = 0;
  for (let targetIndex = 0; targetIndex < routing.length; targetIndex += 1) {
    const route = routing[targetIndex];
    const incoming = route?.incoming_from ?? [];
    const target = rows[targetIndex];
    if (!route || !target?.inputJack) continue;
    for (const sourceIndex of incoming) {
      const source = rows[sourceIndex];
      if (!source?.outputJack || sourceIndex === targetIndex) continue;
      const sourceJack = source.outputJack;
      const targetJack = target.inputJack;
      if (![sourceJack.x, sourceJack.y, targetJack.x, targetJack.y].every(Number.isFinite)) continue;

      const laneOffset = 5 + (feedIndex % 3) * 3;
      const rightLaneX = width > 0 ? width - laneOffset : sourceJack.x + 10;
      const leftLaneX = laneOffset;
      const bottomLaneY = height > 0
        ? height - laneOffset
        : Math.max(...rows.map((row) => row.bottom)) + 8 + laneOffset;
      feedIndex += 1;

      paths.push({
        d: roundedPolyline([
          { x: sourceJack.x, y: sourceJack.y },
          { x: rightLaneX, y: sourceJack.y },
          { x: rightLaneX, y: bottomLaneY },
          { x: leftLaneX, y: bottomLaneY },
          { x: leftLaneX, y: targetJack.y },
          { x: targetJack.x, y: targetJack.y },
        ], 7),
        tone: 'feed',
      });
      dots.push({ x: sourceJack.x, y: sourceJack.y, tone: 'feed' });
      dots.push({ x: targetJack.x, y: targetJack.y, tone: 'feed' });

      if (bottomLaneY - sourceJack.y >= 24) {
        arrows.push({
          points: arrowPoints(rightLaneX, (sourceJack.y + bottomLaneY) / 2, 'down'),
          tone: 'feed',
        });
      }
      if (targetJack.x - leftLaneX >= 12) {
        const arrowX = leftLaneX + Math.min(10, (targetJack.x - leftLaneX) * 0.55);
        arrows.push({
          points: arrowPoints(arrowX, targetJack.y, 'right'),
          tone: 'feed',
        });
      }
    }
  }

  return { width, height, paths, dots, arrows };
}
