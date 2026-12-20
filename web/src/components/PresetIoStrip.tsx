import { useEffect, useRef, useState } from 'react';
import * as api from '../api';
import { ChangeGlow } from './ChangeGlow';
import type { InputLevelView, MetersView, OutputLevelView, PresetView } from '../types';
import { formatNumber } from '../format';

interface BarSpec {
  key: string;
  kind: 'input' | 'output';
  role: string;
  portId: number;
  port: string;
  row: number;
  valueDb: number | null;
  muted: boolean;
  solo: boolean;
}

const INPUT_1_PORTS = new Set([1, 3]);
const INPUT_2_PORTS = new Set([2, 3]);
// Multi Out first, then Output 1/2, Output 1, Output 2.
const MAIN_OUTPUT_PORTS = [19, 1, 4, 5];

// IOMeter fields per preset port id. Sources: qc_mcp docs/METERS.md and
// server.py _METER_PORTS (Multiple Outputs feeds XLR 1/2, Out 3/4 and USB 3/4).
const INPUT_METER_FIELDS: Record<number, string[]> = {
  1: ['input_1'],
  2: ['input_2'],
  3: ['input_1', 'input_2'],
  4: ['return_1'],
  5: ['return_2'],
  6: ['return_1', 'return_2'],
  8: ['usb_input_3l'],
  9: ['usb_input_3r'],
  10: ['usb_input_4l'],
  11: ['usb_input_4r'],
  12: ['usb_input_3l', 'usb_input_3r'],
  13: ['usb_input_4l', 'usb_input_4r'],
};

const OUTPUT_METER_FIELDS: Record<number, string[]> = {
  1: ['xlr_1', 'xlr_2'],
  2: ['out_3', 'out_4'],
  3: ['send_1', 'send_2'],
  4: ['xlr_1'],
  5: ['xlr_2'],
  6: ['out_3'],
  7: ['out_4'],
  8: ['send_1'],
  9: ['send_2'],
  10: ['usb_output_3l'],
  11: ['usb_output_3r'],
  12: ['usb_output_4l'],
  13: ['usb_output_4r'],
  14: ['usb_output_3l', 'usb_output_3r'],
  15: ['usb_output_4l', 'usb_output_4r'],
  19: ['xlr_1', 'xlr_2', 'out_3', 'out_4'],
  20: ['usb_output_2l'],
  21: ['usb_output_2r'],
  22: ['usb_output_2l', 'usb_output_2r'],
};

const METER_FLOOR_DB = -40;
const METER_CEIL_DB = 12;
const ZERO_DB_RATIO = (0 - METER_FLOOR_DB) / (METER_CEIL_DB - METER_FLOOR_DB);
// Meter ballistics, the usual peak-hold meter behaviour: instant attack, steady
// fall-off on release, peak marker held still for a while and then released.
const LIVE_RELEASE_DB_PER_SEC = 30;
const PEAK_HOLD_MS = 1600;
const PEAK_FALL_DB_PER_SEC = 12;
const READOUT_INTERVAL_MS = 120;

function meterFieldsFor(bar: BarSpec): string[] {
  const table = bar.kind === 'input' ? INPUT_METER_FIELDS : OUTPUT_METER_FIELDS;
  return table[bar.portId] ?? [];
}

/** IOMeter levels already are a dB scale: 1 + dB/40. */
function meterLevelToDb(level: number): number {
  if (!Number.isFinite(level) || level <= 0) return METER_FLOOR_DB;
  return Math.max(METER_FLOOR_DB, Math.min(METER_CEIL_DB, -40 * (1 - level)));
}

function ratioForDb(db: number): number {
  if (db <= METER_FLOOR_DB) return 0;
  return Math.min(1, Math.max(0, (db - METER_FLOOR_DB) / (METER_CEIL_DB - METER_FLOOR_DB)));
}

function inputBar(entry: InputLevelView, role: string, key: string): BarSpec {
  return {
    key,
    kind: 'input',
    role,
    portId: entry.port_id,
    port: entry.port,
    row: entry.row,
    valueDb: entry.gain_db,
    muted: false,
    solo: false,
  };
}

function outputBar(entry: OutputLevelView, role: string, key: string): BarSpec {
  return {
    key,
    kind: 'output',
    role,
    portId: entry.port_id,
    port: entry.port,
    row: entry.row,
    valueDb: entry.volume_db,
    muted: entry.mute === true,
    solo: entry.solo === true,
  };
}

function dbLabel(value: number | null): string {
  if (value === null || !Number.isFinite(value)) return '—';
  const text = formatNumber(value, 1);
  return `${value > 0 ? '+' : ''}${text} dB`;
}

function meterNumber(value: number): string {
  if (value <= METER_FLOOR_DB) return '—';
  const text = formatNumber(value, 1);
  return `${value > 0 ? '+' : ''}${text}`;
}

interface LevelBarProps {
  bar: BarSpec;
  liveLevel: number | null;
  peakLevel: number | null;
}

function LevelBar({ bar, liveLevel, peakLevel }: LevelBarProps) {
  const classes = [
    'io-bar',
    bar.kind === 'input' ? 'is-input' : 'is-output',
    bar.muted ? 'is-muted' : '',
    bar.solo ? 'is-solo' : '',
  ]
    .filter(Boolean)
    .join(' ');
  const portText = `${bar.port} · ROW ${bar.row + 1}`;
  const valueText = dbLabel(bar.valueDb);
  const aria = `${bar.role} ${bar.port} ${bar.kind === 'input' ? '输入增益' : '输出音量'} ${valueText}`;

  // Incoming samples for the animation loop: null means no fresh frame.
  const targetsRef = useRef({ sampleDb: METER_FLOOR_DB, peakDb: METER_FLOOR_DB });
  targetsRef.current = {
    sampleDb: liveLevel === null ? METER_FLOOR_DB : meterLevelToDb(liveLevel),
    peakDb: peakLevel === null ? METER_FLOOR_DB : meterLevelToDb(peakLevel),
  };
  const trackRef = useRef<HTMLDivElement | null>(null);
  const fillRef = useRef<HTMLSpanElement | null>(null);
  const peakRef = useRef<HTMLSpanElement | null>(null);
  const liveTextRef = useRef<HTMLSpanElement | null>(null);
  const peakTextRef = useRef<HTMLSpanElement | null>(null);

  useEffect(() => {
    let raf = 0;
    const state = { live: METER_FLOOR_DB, peak: METER_FLOOR_DB, holdUntil: 0, last: 0, lastText: 0 };
    const step = (now: number) => {
      if (state.last === 0) state.last = now;
      const dt = Math.min(0.1, Math.max(0, (now - state.last) / 1000));
      state.last = now;
      const { sampleDb, peakDb } = targetsRef.current;
      const incoming = Math.max(sampleDb, peakDb);

      // Realtime bar: jump up at once, fall back linearly.
      if (incoming > state.live) state.live = incoming;
      else state.live = Math.max(METER_FLOOR_DB, state.live - LIVE_RELEASE_DB_PER_SEC * dt);

      // Peak marker: capture new highs, hold, then fall back slowly.
      if (incoming > state.peak) {
        state.peak = incoming;
        state.holdUntil = now + PEAK_HOLD_MS;
      } else if (now > state.holdUntil) {
        state.peak = Math.max(state.live, state.peak - PEAK_FALL_DB_PER_SEC * dt);
      }
      if (state.peak < state.live) {
        state.peak = state.live;
        state.holdUntil = now + PEAK_HOLD_MS;
      }
      if (state.peak <= METER_FLOOR_DB) state.peak = METER_FLOOR_DB;

      // Whole-pixel positions keep the falling peak marker and bar edge from
      // shimmering on sub-pixel rounding.
      const width = trackRef.current?.clientWidth ?? 0;
      if (fillRef.current) {
        fillRef.current.style.width = `${Math.round(ratioForDb(state.live) * width)}px`;
      }
      if (peakRef.current) {
        peakRef.current.style.transform = `translateX(${Math.round(ratioForDb(state.peak) * width)}px)`;
        peakRef.current.style.opacity = state.peak > METER_FLOOR_DB ? '1' : '0';
      }
      // Digits are throttled so a falling peak does not rewrite the readout every frame.
      if (now - state.lastText >= READOUT_INTERVAL_MS) {
        state.lastText = now;
        if (liveTextRef.current) liveTextRef.current.textContent = meterNumber(state.live);
        if (peakTextRef.current) peakTextRef.current.textContent = meterNumber(state.peak);
      }
      raf = requestAnimationFrame(step);
    };
    raf = requestAnimationFrame(step);
    return () => cancelAnimationFrame(raf);
  }, []);

  const rawLiveDb = liveLevel === null ? METER_FLOOR_DB : meterLevelToDb(liveLevel);
  const rawPeakDb = peakLevel === null ? METER_FLOOR_DB : meterLevelToDb(peakLevel);
  const liveText = liveLevel === null ? '无信号' : meterNumber(rawLiveDb);
  const peakText = peakLevel === null ? '—' : meterNumber(rawPeakDb);
  return (
    <div className={classes} title={`${aria} · 实时 ${liveText} / 峰值 ${peakText} dBFS`}>
      <ChangeGlow value={JSON.stringify([bar.valueDb, bar.muted, bar.solo, bar.port])} />
      <div className="io-bar-head">
        <span className="io-bar-role">{bar.role}</span>
        <span className="io-bar-port">{portText}</span>
        {bar.muted && <span className="io-bar-flag">MUTE</span>}
        {bar.solo && <span className="io-bar-flag is-solo">SOLO</span>}
        <span className="io-bar-value">{valueText}</span>
      </div>
      <div
        ref={trackRef}
        className="io-bar-live"
        role="meter"
        aria-label={`${bar.role} ${bar.port} 实时电平`}
        aria-valuemin={METER_FLOOR_DB}
        aria-valuemax={METER_CEIL_DB}
        aria-valuenow={Math.round(rawLiveDb * 10) / 10}
        aria-valuetext={`${liveText} dBFS`}
      >
        <span ref={fillRef} className="io-bar-live-fill" />
        <span ref={peakRef} className="io-bar-live-peak" />
        <span className="io-bar-live-zero" style={{ left: `${ZERO_DB_RATIO * 100}%` }} />
      </div>
      <div className="io-bar-readout" aria-hidden="true">
        <span ref={liveTextRef} className="io-readout-value">—</span>/<span ref={peakTextRef} className="io-readout-value">—</span>
        <span className="io-readout-unit"> dBFS</span>
      </div>
    </div>
  );
}

export function PresetIoStrip({ preset }: { preset: PresetView }) {
  const [meters, setMeters] = useState<MetersView | null>(null);

  useEffect(() => {
    let cancelled = false;
    let timer = 0;
    const tick = async () => {
      if (!document.hidden) {
        try {
          const next = await api.getMeters();
          if (!cancelled) setMeters(next);
        } catch {
          if (!cancelled) setMeters(null);
        }
      }
      if (!cancelled) timer = window.setTimeout(tick, 60);
    };
    void tick();
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, []);

  const inputs = preset.io_levels?.inputs ?? [];
  const outputs = preset.io_levels?.outputs ?? [];
  const usedInputRows = new Set<number>();
  const usedOutputRows = new Set<number>();

  const findInput = (ports: Set<number>) => inputs.find((entry) => ports.has(entry.port_id));
  const in1Entry = findInput(INPUT_1_PORTS);
  const in2Entry = findInput(INPUT_2_PORTS);
  if (in1Entry) usedInputRows.add(in1Entry.row);
  if (in2Entry) usedInputRows.add(in2Entry.row);

  let mainEntry: OutputLevelView | undefined;
  for (const portId of MAIN_OUTPUT_PORTS) {
    mainEntry = outputs.find((entry) => entry.port_id === portId);
    if (mainEntry) break;
  }
  if (mainEntry) usedOutputRows.add(mainEntry.row);

  const pinned: BarSpec[] = [];
  if (in1Entry) pinned.push(inputBar(in1Entry, 'IN 1', 'in-1'));
  if (in2Entry) pinned.push(inputBar(in2Entry, 'IN 2', 'in-2'));
  if (mainEntry) pinned.push(outputBar(mainEntry, 'MAIN OUT', 'out-main'));

  const extras: BarSpec[] = [
    ...inputs
      .filter((entry) => !usedInputRows.has(entry.row))
      .map((entry) => inputBar(entry, 'INPUT', `in-${entry.row}`)),
    ...outputs
      .filter((entry) => !usedOutputRows.has(entry.row))
      .map((entry) => outputBar(entry, 'OUTPUT', `out-${entry.row}`)),
  ];

  const bars = [...pinned, ...extras];
  if (bars.length === 0) return null;

  const fresh = Boolean(
    meters?.active && meters.age_ms !== null && meters.age_ms <= 300,
  );
  const fields = meters?.fields ?? {};
  const peaks = meters?.peak ?? {};
  const levelsFor = (bar: BarSpec): { live: number | null; peak: number | null } => {
    if (!fresh) return { live: null, peak: null };
    let live = 0;
    let peak = 0;
    let found = false;
    for (const name of meterFieldsFor(bar)) {
      const value = fields[name];
      if (typeof value === 'number' && Number.isFinite(value)) {
        found = true;
        if (value > live) live = value;
      }
      const peakValue = peaks[name];
      if (typeof peakValue === 'number' && Number.isFinite(peakValue) && peakValue > peak) {
        peak = peakValue;
      }
    }
    if (!found) return { live: null, peak: null };
    return { live, peak: peak > 0 ? peak : null };
  };

  return (
    <section className="io-strip" aria-label="当前预设音量">
      <span className="io-strip-label">音量 · 实时</span>
      <div className="io-bars">
        {pinned.map((bar) => {
          const levels = levelsFor(bar);
          return <LevelBar key={bar.key} bar={bar} liveLevel={levels.live} peakLevel={levels.peak} />;
        })}
        {pinned.length > 0 && extras.length > 0 && (
          <span className="io-strip-sep" aria-hidden="true" />
        )}
        {extras.map((bar) => {
          const levels = levelsFor(bar);
          return <LevelBar key={bar.key} bar={bar} liveLevel={levels.live} peakLevel={levels.peak} />;
        })}
      </div>
    </section>
  );
}
