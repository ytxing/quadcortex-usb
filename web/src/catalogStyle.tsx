import type { ComponentType, CSSProperties } from 'react';
import {
  IconAdjustmentsHorizontal,
  IconBolt,
  IconClockHour4,
  IconCpu,
  IconFilter,
  IconGuitarPick,
  IconRoute,
  IconSparkles,
  IconSpeakerphone,
  IconWaveSine,
  IconWaveSquare,
} from '@tabler/icons-react';

export interface CategoryStyle {
  key: string;
  label: string;
  color: string;
  soft: string;
  Icon: ComponentType<{ size?: number | string; stroke?: number; className?: string }>;
}

const STYLES: Record<string, CategoryStyle> = {
  drive: { key: 'drive', label: 'DRIVE', color: '#ff8652', soft: 'rgba(255, 134, 82, 0.16)', Icon: IconBolt },
  amp: { key: 'amp', label: 'AMP', color: '#ffc04d', soft: 'rgba(255, 192, 77, 0.15)', Icon: IconSpeakerphone },
  cab: { key: 'cab', label: 'CAB', color: '#f2d16b', soft: 'rgba(242, 209, 107, 0.14)', Icon: IconSpeakerphone },
  comp: { key: 'comp', label: 'DYNAMICS', color: '#4fd8cb', soft: 'rgba(79, 216, 203, 0.14)', Icon: IconAdjustmentsHorizontal },
  eq: { key: 'eq', label: 'EQ', color: '#9ad65a', soft: 'rgba(154, 214, 90, 0.15)', Icon: IconAdjustmentsHorizontal },
  delay: { key: 'delay', label: 'DELAY', color: '#66a9ff', soft: 'rgba(102, 169, 255, 0.16)', Icon: IconClockHour4 },
  mod: { key: 'mod', label: 'MOD', color: '#b494ff', soft: 'rgba(180, 148, 255, 0.16)', Icon: IconWaveSine },
  reverb: { key: 'reverb', label: 'REVERB', color: '#5ed8e8', soft: 'rgba(94, 216, 232, 0.15)', Icon: IconSparkles },
  pitch: { key: 'pitch', label: 'PITCH', color: '#ff92bd', soft: 'rgba(255, 146, 189, 0.15)', Icon: IconWaveSquare },
  wah: { key: 'wah', label: 'WAH / FILTER', color: '#ff7ea8', soft: 'rgba(255, 126, 168, 0.15)', Icon: IconFilter },
  capture: { key: 'capture', label: 'CAPTURE', color: '#d7dee8', soft: 'rgba(215, 222, 232, 0.13)', Icon: IconCpu },
  utility: { key: 'utility', label: 'UTILITY', color: '#9aa8b8', soft: 'rgba(154, 168, 184, 0.14)', Icon: IconRoute },
  other: { key: 'other', label: 'DEVICE', color: '#a6b0bd', soft: 'rgba(166, 176, 189, 0.14)', Icon: IconGuitarPick },
};

export function categoryStyle(category: string): CategoryStyle {
  const value = category.toLowerCase();
  if (value.includes('overdrive') || value.includes('distortion') || value.includes('fuzz') || value.includes('drive')) return STYLES.drive;
  if (value.includes('amplifier') || value.includes('amp')) return STYLES.amp;
  if (value.includes('cabsim') || value.includes('cab') || value.includes('ir')) return STYLES.cab;
  if (value.includes('compressor')) return STYLES.comp;
  if (value.includes('equalizer') || value.includes('eq')) return STYLES.eq;
  if (value.includes('delay')) return STYLES.delay;
  if (value.includes('modulation')) return STYLES.mod;
  if (value.includes('reverb')) return STYLES.reverb;
  if (value.includes('pitch')) return STYLES.pitch;
  if (value.includes('wah') || value.includes('filter')) return STYLES.wah;
  if (value.includes('capture')) return STYLES.capture;
  if (value.includes('utility') || value.includes('splitter') || value.includes('mixer') || value.includes('fx loop')) return STYLES.utility;
  return STYLES.other;
}

export function categoryVars(style: CategoryStyle): CSSProperties {
  return { '--cat': style.color, '--cat-soft': style.soft } as CSSProperties;
}

export const CATEGORY_FILTERS = [
  { value: '', label: '全部分类' },
  { value: 'Overdrive', label: 'Overdrive' },
  { value: 'Amplifier', label: 'Amplifier' },
  { value: 'Cabsim', label: 'Cab / IR' },
  { value: 'Compressor', label: 'Compressor' },
  { value: 'Equalizer', label: 'Equalizer' },
  { value: 'Delay', label: 'Delay' },
  { value: 'Modulation', label: 'Modulation' },
  { value: 'Reverb', label: 'Reverb' },
  { value: 'Pitch', label: 'Pitch' },
  { value: 'Wah', label: 'Wah' },
  { value: 'Capture', label: 'Capture' },
  { value: 'Utility', label: 'Utility' },
];
