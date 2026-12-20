import { useLayoutEffect, useRef, useState } from 'react';
import type { CSSProperties } from 'react';
import { ChangeGlow } from './ChangeGlow';
import { PresetIoStrip } from './PresetIoStrip';
import { IconFlask } from '@tabler/icons-react';
import type { BlockView, PresetView, RoutingRow } from '../types';
import { categoryStyle, categoryVars } from '../catalogStyle';
import { formatNumber, positionLabel, sceneLetter, sceneTitle } from '../format';
import { buildSignalWires, EMPTY_WIRE_GEOMETRY, measureWireRows } from '../signalWires';
import type { SignalWireGeometry } from '../signalWires';

interface SignalChainProps {
  preset: PresetView;
  selected: { row: number; column: number } | null;
  interactive: boolean;
  busy: string | null;
  onSelect: (row: number, column: number) => void;
}

function BlockCard({
  block,
  selected,
  disabled,
  onSelect,
}: {
  block: BlockView;
  selected: boolean;
  disabled: boolean;
  onSelect: () => void;
}) {
  const style = categoryStyle(block.category);
  const Icon = style.Icon;
  return (
    <button
      type="button"
      className={`block-card ${selected ? 'is-selected' : ''} ${block.bypass ? 'is-bypassed' : ''}`}
      style={categoryVars(style) as CSSProperties}
      onClick={onSelect}
      disabled={disabled}
      aria-pressed={selected}
      aria-label={`模块 行${block.row + 1} 列${block.column + 1} ${block.model}`}
      title={`${block.model} · ${block.category}${block.bypass ? ' · 已旁路' : ''}`}
    >
      <ChangeGlow value={JSON.stringify([block.model_id, block.revision, block.bypass])} />
      <span className="block-strip" aria-hidden="true" />
      <span className="block-top">
        <span className="block-icon">
          <Icon size={15} stroke={1.8} />
        </span>
        {block.bypass ? (
          <span className="block-bypass-tag">BYPASS</span>
        ) : (
          <span className="block-col">{String(block.column + 1).padStart(2, '0')}</span>
        )}
        <span className="block-led" aria-hidden="true" />
      </span>
      <span className="block-name">{block.model}</span>
      <span className="block-meta">
        <span className="block-category">{style.label}</span>
      </span>
    </button>
  );
}

function Port({
  direction,
  row,
  label,
  state,
}: {
  direction: 'in' | 'out';
  row: number;
  label: string;
  state: 'active' | 'branch' | 'empty';
}) {
  return (
    <div className={`port port-${direction} ${state === 'active' ? '' : `is-${state}`}`}>
      {direction === 'in' && <span className="port-jack" aria-hidden="true" />}
      <div className="port-text">
        <span className="port-role">
          {direction === 'in' ? 'IN' : 'OUT'} · ROW {row + 1}
        </span>
        <strong title={label}>{label}</strong>
      </div>
      {direction === 'out' && <span className="port-jack" aria-hidden="true" />}
    </div>
  );
}

function ChainRow({
  row,
  routing,
  blocks,
  selected,
  interactive,
  onSelect,
}: {
  row: number;
  routing: RoutingRow;
  blocks: (BlockView | null)[];
  selected: { row: number; column: number } | null;
  interactive: boolean;
  onSelect: (row: number, column: number) => void;
}) {
  const hasBlocks = blocks.some((block) => block !== null);
  const incoming = routing.incoming_from ?? [];
  const branchInput =
    routing.split_branch && hasBlocks && routing.input_id <= 0 && incoming.length === 0;
  const branchOutput = routing.split_branch && hasBlocks && routing.output_id <= 0;
  const inputLabel =
    routing.input_id > 0
      ? routing.input
      : incoming.length > 0
        ? 'Input'
        : hasBlocks
            ? '无输入'
            : '未路由';
  const outputLabel =
    routing.output_id > 0
      ? routing.output
      : hasBlocks
          ? '无输出'
          : '未路由';
  const inputState: 'active' | 'branch' | 'empty' = routing.active
    ? 'active'
    : (routing.split_branch || incoming.length > 0) && hasBlocks
      ? 'branch'
      : 'empty';
  const outputState: 'active' | 'branch' | 'empty' = routing.active
    ? 'active'
    : routing.split_branch && hasBlocks
      ? 'branch'
      : 'empty';
  const rowClass = routing.active
    ? 'is-active'
    : hasBlocks
      ? 'is-populated'
      : 'is-inactive';
  return (
    <div className={`chain-row-wrap ${rowClass}`}>
      <div className="chain-row">
        {branchInput ? <div className="branch-port-spacer" aria-hidden="true" /> : (
          <Port direction="in" row={row} label={inputLabel} state={inputState} />
        )}
        <div className="slots">
          {routing.active && (
            <div className="rail" aria-hidden="true">
              <span className="rail-flow" />
            </div>
          )}
          {Array.from({ length: 8 }).map((_, column) => {
            const block = blocks[column] ?? null;
            if (!block) {
              return (
                <div className="slot-empty" key={column} aria-hidden="true">
                  <span>{String(column + 1).padStart(2, '0')}</span>
                </div>
              );
            }
            return (
              <BlockCard
                key={column}
                block={block}
                selected={selected?.row === row && selected.column === column}
                disabled={!interactive}
                onSelect={() => onSelect(row, column)}
              />
            );
          })}
        </div>
        {branchOutput ? <div className="branch-port-spacer" aria-hidden="true" /> : (
          <Port direction="out" row={row} label={outputLabel} state={outputState} />
        )}
      </div>
    </div>
  );
}

function SignalWires({ geometry }: { geometry: SignalWireGeometry }) {
  if (geometry.paths.length === 0 || geometry.width <= 0 || geometry.height <= 0) return null;
  return (
    <svg
      className="signal-wires"
      aria-hidden="true"
      focusable="false"
      width={geometry.width}
      height={geometry.height}
      viewBox={`0 0 ${geometry.width} ${geometry.height}`}
    >
      <g className="wire-lines">
        {geometry.paths.map((path, index) => (
          <path key={index} className={`wire-path is-${path.tone}`} d={path.d} />
        ))}
      </g>
      {geometry.dots.map((dot, index) => (
        <circle key={index} className={`wire-dot is-${dot.tone}`} cx={dot.x} cy={dot.y} r="2.6" />
      ))}
      {geometry.arrows.map((arrow, index) => (
        <polygon key={index} className={`wire-arrow is-${arrow.tone}`} points={arrow.points} />
      ))}
    </svg>
  );
}

function busyLabel(busy: string | null): string | null {
  if (!busy) return null;
  if (busy === 'refresh') return '正在读取当前预设…';
  if (busy === 'scene') return '正在切换场景…';
  if (busy === 'bypass') return '正在修改旁路…';
  if (busy.startsWith('param:')) return '正在写入参数…';
  return '处理中…';
}

export function SignalChain({ preset, selected, interactive, busy, onSelect }: SignalChainProps) {
  const pending = busyLabel(busy);
  const boardRef = useRef<HTMLDivElement | null>(null);
  const [wires, setWires] = useState<SignalWireGeometry>(EMPTY_WIRE_GEOMETRY);

  useLayoutEffect(() => {
    const board = boardRef.current;
    if (!board || typeof ResizeObserver === 'undefined') {
      setWires(EMPTY_WIRE_GEOMETRY);
      return;
    }
    let frame = 0;
    const measure = () => {
      const rect = board.getBoundingClientRect();
      const next = buildSignalWires(
        measureWireRows(board),
        preset.routing,
        rect.width,
        rect.height,
      );
      setWires((previous) => (
        JSON.stringify(previous) === JSON.stringify(next) ? previous : next
      ));
    };
    const schedule = () => {
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(measure);
    };
    measure();
    const observer = new ResizeObserver(schedule);
    observer.observe(board);
    board.querySelectorAll<HTMLElement>('.chain-row-wrap, .slots').forEach((element) => observer.observe(element));
    window.addEventListener('resize', schedule);
    if (document.fonts?.ready) {
      document.fonts.ready.then(schedule).catch(() => undefined);
    }
    return () => {
      cancelAnimationFrame(frame);
      observer.disconnect();
      window.removeEventListener('resize', schedule);
    };
  }, [preset.routing, preset.blocks]);

  return (
    <section className="chain-panel" aria-label="当前预设信号链">
      {preset.mode === 'demo' && (
        <div className="demo-banner" role="note">
          <span className="demo-banner-mark">
            <IconFlask size={16} />
            DEMO
          </span>
          <p>
            <strong>离线演示</strong>
            当前是演示数据，修改只保存在内存，不会写入设备。
          </p>
        </div>
      )}

      <header className="chain-head">
        <div className="chain-title">
          <span className="eyebrow">SIGNAL PATH / 4×8 GRID</span>
          <h1>{preset.name}</h1>
        </div>
        <div className="chain-meta">
          <div className="chain-metric metric-scene">
            <span className="metric-label">SCENE</span>
            <strong>{sceneLetter(preset.scene)}</strong>
            <em>{sceneTitle(preset.scene_labels, preset.scene)}</em>
          </div>
          <div className="chain-metric">
            <span className="metric-label">TEMPO</span>
            <strong>{preset.tempo !== null ? formatNumber(preset.tempo, 1) : '—'}</strong>
            <em>BPM</em>
          </div>
          <div className="chain-metric metric-position">
            <span className="metric-label">POSITION</span>
            <strong className="metric-text">{positionLabel(preset.position)}</strong>
          </div>
          <div className="chain-metric">
            <span className="metric-label">BLOCKS</span>
            <strong>{preset.block_count}</strong>
            <em>/ 32</em>
          </div>
        </div>
      </header>

      <PresetIoStrip preset={preset} />

      {pending && (
        <div className="chain-pending" role="status">
          <span className="pending-spinner" aria-hidden="true" />
          {pending}
        </div>
      )}

      <div className="chain-scroll">
        <div ref={boardRef} className={`chain-board ${interactive ? '' : 'is-locked'}`}>
          <SignalWires geometry={wires} />
          {Array.from({ length: 4 }).map((_, row) => (
            <ChainRow
              key={row}
              row={row}
              routing={preset.routing[row]}
              blocks={preset.blocks[row] ?? []}
              selected={selected}
              interactive={interactive}
              onSelect={onSelect}
            />
          ))}
        </div>
      </div>
    </section>
  );
}
