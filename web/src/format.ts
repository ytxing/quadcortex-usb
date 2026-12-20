import type { ParameterView, PositionView } from './types';

export const SCENE_LETTERS = ['A', 'B', 'C', 'D', 'E', 'F', 'G', 'H'];

export function sceneLetter(scene: number): string {
  return SCENE_LETTERS[scene] ?? '?';
}

export function sceneTitle(labels: string[] | undefined, scene: number): string {
  const label = labels?.[scene]?.trim();
  return label || `场景 ${sceneLetter(scene)}`;
}

export function argbToHex(value: number): string | null {
  if (!Number.isFinite(value) || value === 0) return null;
  const rgb = (value >>> 0) & 0xffffff;
  return `#${rgb.toString(16).padStart(6, '0')}`;
}

export function positionLabel(position: PositionView | null | undefined): string {
  if (!position) return '位置未确认';
  const slot = position.index === null || position.index === undefined ? '—' : `#${position.index}`;
  if (position.is_factory) return `Factory · ${slot}`;
  if (position.is_plugin) return `Plugin · ${slot}`;
  if (position.is_downloads) return `Downloads · ${slot}`;
  const key = position.folder_key || '';
  if (/my presets/i.test(key)) return `My Presets · ${slot}`;
  if (key.toLowerCase() === 'demo') return `演示槽 ${slot}`;
  if (!key) return `用户槽 ${slot}`;
  const tail = key.split('/').filter(Boolean).pop() || key;
  return `${tail} · ${slot}`;
}

export function formatNumber(value: number, precision = 2): string {
  if (!Number.isFinite(value)) return '—';
  const fixed = value.toFixed(Math.max(0, Math.min(4, precision)));
  if (fixed.includes('.')) {
    return fixed.replace(/0+$/, '').replace(/\.$/, '');
  }
  return fixed;
}

export function formatParameterValue(param: ParameterView, value: number | string | null | undefined): string {
  if (value === null || value === undefined) return '—';
  if (param.type === 'options') {
    const index = typeof value === 'number' ? value : Number(value);
    return param.options?.[index]?.label ?? '—';
  }
  if (typeof value === 'string') return value || '—';
  if (typeof value !== 'number' || !Number.isFinite(value)) return '—';
  if (param.type === 'readonly') return formatNumber(value, Math.abs(value) < 10 ? 3 : 2);
  const precision = param.precision ?? 2;
  const text = formatNumber(value, precision);
  if (param.value_kind === 'raw') return text;
  return param.unit ? `${text} ${param.unit}` : text;
}

export function parameterKindHint(param: ParameterView): string {
  switch (param.value_kind) {
    case 'display':
      return param.unit ? `显示值 · ${param.unit}` : '显示值';
    case 'raw':
      return '原始值 0..1';
    case 'int':
      return param.unit ? `整数 · ${param.unit}` : '整数';
    case 'option':
    case 'text_option':
      return '枚举选项';
    default:
      return '只读';
  }
}
