import type { CSSProperties } from 'react';
import { ChangeGlow } from './ChangeGlow';
import { Tooltip } from '@mantine/core';
import { IconPlayerPlay } from '@tabler/icons-react';
import type { PresetView } from '../types';
import { argbToHex, SCENE_LETTERS, sceneLetter, sceneTitle } from '../format';

interface SceneDeckProps {
  preset: PresetView | null;
  interactive: boolean;
  busy: string | null;
  onSwitch: (scene: number) => void;
}

export function SceneDeck({ preset, interactive, busy, onSwitch }: SceneDeckProps) {
  const switching = busy === 'scene';
  return (
    <section className="scene-deck" aria-label="场景切换">
      <header className="scene-head">
        <div>
          <span className="eyebrow">SCENES / A–H</span>
          <h2>场景</h2>
        </div>
        <p className="scene-hint">
          <IconPlayerPlay size={13} />
          {preset ? `当前 ${sceneLetter(preset.scene)}` : '未载入预设'}
          <span>切换不会保存预设</span>
        </p>
      </header>
      <div className="scene-grid" role="group" aria-label="八个场景">
        {SCENE_LETTERS.map((letter, index) => {
          const hasPreset = preset !== null;
          const current = hasPreset && preset.scene === index;
          const isDefault = hasPreset && preset.default_scene === index;
          const label = hasPreset ? sceneTitle(preset.scene_labels, index) : '未载入预设';
          const color = hasPreset ? argbToHex(preset.scene_colors?.[index] ?? 0) : null;
          const canSwitch = hasPreset && interactive && !switching && !current;
          const tip = current
            ? `当前场景 ${letter} · ${label}`
            : hasPreset
              ? `切换到 ${letter} · ${label}`
              : '连接后可切换';
          const style = {
            '--scene-color': color ?? '#7c8794',
          } as CSSProperties;
          return (
            <Tooltip key={letter} label={tip} withArrow openDelay={260} events={{ hover: true, focus: true, touch: false }}>
              <button
                type="button"
                className={`scene-pad ${current ? 'is-current' : ''} ${hasPreset ? '' : 'is-ghost'} ${
                  isDefault ? 'is-default' : ''
                }`}
                style={style}
                disabled={!canSwitch}
                aria-pressed={current}
                aria-current={current ? 'true' : undefined}
                aria-label={`场景 ${letter} ${label}`}
                onClick={() => {
                  if (canSwitch) onSwitch(index);
                }}
              >
                <ChangeGlow value={JSON.stringify([label, current, isDefault])} />
                <span className="scene-color-bar" aria-hidden="true" />
                <span className="scene-top">
                  <span className="scene-letter">{letter}</span>
                  <span className="scene-tags">
                    {isDefault && <span className="scene-tag default">默认</span>}
                    {current && <span className="scene-tag current">当前</span>}
                  </span>
                </span>
                <span className="scene-name">{label}</span>
                <span className="scene-tail">
                  <span className="scene-led" aria-hidden="true" />
                  {current ? 'ACTIVE' : hasPreset ? 'SWITCH' : '—'}
                </span>
              </button>
            </Tooltip>
          );
        })}
      </div>
    </section>
  );
}
