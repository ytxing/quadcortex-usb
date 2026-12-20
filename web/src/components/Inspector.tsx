import { useEffect, useState } from 'react';
import { ChangeGlow } from './ChangeGlow';
import {
  Alert,
  Button,
  Loader,
  NumberInput,
  ScrollArea,
  Select,
  Slider,
  Switch,
  Tabs,
  Tooltip,
} from '@mantine/core';
import {
  IconAdjustmentsHorizontal,
  IconAlertTriangle,
  IconInfoCircle,
  IconRefresh,
  IconRoute,
} from '@tabler/icons-react';
import type { BlockView, ParameterView, PresetView, SessionView, ValueKind } from '../types';
import { categoryStyle } from '../catalogStyle';
import {
  formatNumber,
  formatParameterValue,
  parameterKindHint,
  sceneLetter,
} from '../format';
import type { Cell, CommitResult } from '../useController';

interface InspectorProps {
  preset: PresetView | null;
  session: SessionView;
  selected: Cell | null;
  parameters: ParameterView[] | null;
  paramsScene: number | null;
  paramsLoading: boolean;
  paramsError: string | null;
  busyParamId: number | null;
  interactive: boolean;
  onToggleBypass: (row: number, column: number, bypassed: boolean) => void;
  onCommit: (
    cell: Cell,
    param: ParameterView,
    kind: ValueKind,
    value: number,
  ) => Promise<CommitResult>;
  onRetry: () => void;
}

function InspectorPlaceholder({
  connected,
  presetLoaded,
}: {
  connected: boolean;
  presetLoaded: boolean;
}) {
  return (
    <div className="inspector-placeholder">
      <div className="placeholder-glyph" aria-hidden="true">
        <IconAdjustmentsHorizontal size={30} stroke={1.4} />
      </div>
      <span className="eyebrow">参数</span>
      <h2>{connected ? (presetLoaded ? '未选择模块' : '正在读取预设') : '未连接'}</h2>
      <p>
        {connected
          ? presetLoaded
            ? '点击信号链中的模块查看参数。'
            : '预设载入后显示参数。'
          : '连接设备或进入离线演示后查看参数。'
        }
      </p>
    </div>
  );
}

function ParameterControl({
  param,
  scene,
  disabled,
  pending,
  onCommit,
}: {
  param: ParameterView;
  scene: number;
  disabled: boolean;
  pending: boolean;
  onCommit: (param: ParameterView, kind: ValueKind, value: number) => Promise<CommitResult>;
}) {
  const editableContinuous = param.type === 'continuous' && param.editable;
  const editableOptions = param.type === 'options' && param.editable;
  const serverValue = typeof param.current === 'number' ? param.current : null;
  const min = param.min ?? 0;
  const max = param.max ?? 1;
  const step = param.step ?? 0.01;
  const precision = param.precision ?? 2;
  const [draft, setDraft] = useState<number | string>(serverValue ?? '');
  const [localPending, setLocalPending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setDraft(serverValue ?? '');
    setError(null);
  }, [serverValue, param.id, param.value_kind, scene]);

  const locked = disabled || pending || localPending;

  const commitContinuous = async (rawValue: number) => {
    if (serverValue === null || locked) return;
    if (!Number.isFinite(rawValue)) {
      setDraft(serverValue);
      setError('请输入有效数字，未写入');
      return;
    }
    const rounded =
      param.value_kind === 'int'
        ? Math.round(rawValue)
        : Number(rawValue.toFixed(Math.max(0, Math.min(4, precision))));
    if (rounded < min - 1e-9 || rounded > max + 1e-9) {
      setDraft(serverValue);
      setError(
        `超出范围 ${formatNumber(min, precision)}–${formatNumber(max, precision)}${
          param.unit ? ` ${param.unit}` : ''
        }，未写入`,
      );
      return;
    }
    if (Math.abs(rounded - serverValue) <= 1e-9) {
      setDraft(serverValue);
      setError(null);
      return;
    }
    setError(null);
    setLocalPending(true);
    const result = await onCommit(param, param.value_kind, rounded);
    setLocalPending(false);
    if (!result.ok) {
      setDraft(serverValue);
      setError(result.error);
    }
  };

  const commitOption = async (value: string | null) => {
    if (value === null || locked) return;
    const index = Number(value);
    if (!Number.isFinite(index) || (serverValue !== null && index === serverValue)) return;
    setError(null);
    setLocalPending(true);
    const result = await onCommit(param, param.value_kind, index);
    setLocalPending(false);
    if (!result.ok) setError(result.error);
  };

  const header = (
    <div className="param-head">
      <div className="param-title">
        <span className="param-name">{param.name}</span>
        {param.scene_mode && (
          <Tooltip label={`该参数按场景保存，当前为场景 ${sceneLetter(scene)}。`} withArrow>
            <span className="param-badge scene">场景参数</span>
          </Tooltip>
        )}
        {param.value_kind === 'raw' && (
          <Tooltip
            label={
              param.conversion_error
                ? `缺少显示换算（${param.conversion_error}），按 0..1 原值编辑。`
                : '模型目录没有显示范围，按 0..1 原值编辑。'
            }
            multiline
            w={270}
            withArrow
          >
            <span className="param-badge warn">RAW 0..1</span>
          </Tooltip>
        )}
      </div>
      <div className="param-head-right">
        <span className="param-kind">{parameterKindHint(param)}</span>
        {(pending || localPending) && <Loader size={12} color="currentColor" />}
      </div>
    </div>
  );

  if (editableContinuous && serverValue !== null) {
    const numericDraft = typeof draft === 'number' && Number.isFinite(draft) ? draft : serverValue;
    const clamped = Math.min(max, Math.max(min, numericDraft));
    const marks = [
      { value: min, label: formatNumber(min, precision) },
      { value: max, label: formatNumber(max, precision) },
    ];
    return (
      <div className={`param-card ${pending || localPending ? 'is-pending' : ''}`}>
        <ChangeGlow value={JSON.stringify([param.current, param.scene_values])} />
        {header}
        <div className="param-control-row">
          <div className="param-slider-wrap">
            <Slider
              value={clamped}
              onChange={(value) => {
                setDraft(value);
                if (error) setError(null);
              }}
              onChangeEnd={(value) => void commitContinuous(value)}
              min={min}
              max={max}
              step={step}
              precision={precision}
              marks={marks}
              disabled={locked}
              color="acid"
              label={(value) =>
                `${formatNumber(value, precision)}${param.unit ? ` ${param.unit}` : ''}`
              }
              aria-label={`${param.name} 滑条`}
              classNames={{
                root: 'param-slider',
                track: 'param-slider-track',
                bar: 'param-slider-bar',
                thumb: 'param-slider-thumb',
                label: 'param-slider-label',
                mark: 'param-slider-mark',
                markLabel: 'param-slider-mark-label',
              }}
            />
          </div>
          <NumberInput
            value={draft}
            onChange={(value) => {
              setDraft(value);
              if (error) setError(null);
            }}
            onBlur={() => {
              if (typeof draft === 'number') void commitContinuous(draft);
              else {
                setDraft(serverValue);
                setError('请输入有效数字，未写入');
              }
            }}
            onKeyDown={(event) => {
              if (event.key === 'Enter') {
                event.currentTarget.blur();
              } else if (event.key === 'Escape') {
                setDraft(serverValue);
                setError(null);
              }
            }}
            min={min}
            max={max}
            step={step}
            decimalScale={precision}
            clampBehavior="none"
            hideControls
            suffix={param.unit && param.value_kind !== 'raw' ? ` ${param.unit}` : undefined}
            disabled={locked}
            aria-label={`${param.name} 数值`}
            classNames={{ root: 'param-number', input: 'param-number-input' }}
          />
        </div>
        {error && (
          <div className="param-error" role="alert">
            {error}
          </div>
        )}
      </div>
    );
  }

  if (editableOptions) {
    const options = param.options ?? [];
    const selectData = options.map((option) => ({
      value: String(option.value),
      label: option.label,
    }));
    const current = typeof param.current === 'number' ? String(param.current) : null;
    return (
      <div className={`param-card ${pending || localPending ? 'is-pending' : ''}`}>
        <ChangeGlow value={JSON.stringify([param.current, param.scene_values])} />
        {header}
        <Select
          data={selectData}
          value={current}
          onChange={(value) => void commitOption(value)}
          allowDeselect={false}
          disabled={locked}
          placeholder="选择选项"
          nothingFoundMessage="无可用选项"
          maxDropdownHeight={280}
          comboboxProps={{ withinPortal: true }}
          aria-label={`${param.name} 选项`}
          classNames={{ input: 'param-select-input' }}
        />
        {error && (
          <div className="param-error" role="alert">
            {error}
          </div>
        )}
      </div>
    );
  }

  return (
    <div className="param-card is-readonly">
      <div className="param-head">
        <div className="param-title">
          <span className="param-name">{param.name}</span>
          {param.scene_mode && <span className="param-badge scene">场景参数</span>}
        </div>
        <span className="param-kind">只读</span>
      </div>
      <div className="readonly-value">{formatParameterValue(param, param.current)}</div>
      <p className="readonly-reason">
        {param.readonly_reason || '只读参数，网页中不能修改。'}
      </p>
    </div>
  );
}

function SceneValuesTable({ parameters, scene }: { parameters: ParameterView[]; scene: number }) {
  const rows = parameters.filter((param) => {
    if (param.scene_mode) return true;
    const unique = new Set(param.scene_values.map((value) => (value === null ? '∅' : String(value))));
    return unique.size > 1;
  });

  if (rows.length === 0) {
    return (
      <div className="scene-values-empty">
        <IconInfoCircle size={24} stroke={1.4} />
        <strong>没有场景参数</strong>
        <p>所有参数在 A–H 场景共用同一个值。</p>
      </div>
    );
  }

  return (
    <div className="scene-table-wrap">
      <p className="scene-table-hint">
        各场景的当前值，高亮列为当前场景 {sceneLetter(scene)}。
      </p>
      <table className="scene-table">
        <thead>
          <tr>
            <th scope="col">参数</th>
            {Array.from({ length: 8 }).map((_, index) => (
              <th key={index} scope="col" className={index === scene ? 'is-current-scene' : ''}>
                {sceneLetter(index)}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((param) => (
            <tr key={param.id}>
              <th scope="row">
                <span>{param.name}</span>
                {param.scene_mode && <em>SCN</em>}
              </th>
              {Array.from({ length: 8 }).map((__, index) => {
                const text = formatParameterValue(param, param.scene_values[index]);
                return (
                  <td
                    key={index}
                    className={index === scene ? 'is-current-scene' : ''}
                    title={`${param.name} · 场景 ${sceneLetter(index)}：${text}`}
                  >
                    {text}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function ParameterSkeleton() {
  return (
    <div className="param-skeleton" aria-label="正在读取参数" role="status">
      {[0, 1, 2, 3, 4].map((index) => (
        <div className="param-skeleton-card" key={index}>
          <span className="skel skel-line" style={{ width: `${32 + (index % 3) * 14}%` }} />
          <span className="skel skel-slider" />
          <span className="skel skel-line short" />
        </div>
      ))}
    </div>
  );
}

export function Inspector({
  preset,
  session,
  selected,
  parameters,
  paramsScene,
  paramsLoading,
  paramsError,
  busyParamId,
  interactive,
  onToggleBypass,
  onCommit,
  onRetry,
}: InspectorProps) {
  const [tab, setTab] = useState<string>('params');
  const connected = session.state === 'connected';

  if (!connected || !preset || !selected) {
    return (
      <aside className="inspector" aria-label="参数检查器">
        <InspectorPlaceholder connected={connected} presetLoaded={preset !== null} />
      </aside>
    );
  }

  const block: BlockView | null = preset.blocks[selected.row]?.[selected.column] ?? null;
  if (!block) {
    return (
      <aside className="inspector" aria-label="参数检查器">
        <InspectorPlaceholder connected presetLoaded />
      </aside>
    );
  }

  const style = categoryStyle(block.category);
  const Icon = style.Icon;
  const scene = preset.scene;
  const aligned = paramsScene === scene;
  const shownParameters = aligned ? parameters : null;
  const loading = paramsLoading || (parameters !== null && !aligned);
  const cell: Cell = { row: selected.row, column: selected.column };
  const sceneParams = shownParameters?.filter((param) => !param.hidden) ?? [];
  const hiddenParams = shownParameters?.filter((param) => param.hidden) ?? [];

  return (
    <aside className="inspector" aria-label="参数检查器">
      <header className="inspector-head">
        <div className="inspector-title-row">
          <div className="inspector-icon" style={{ color: style.color, background: style.soft }}>
            <Icon size={23} stroke={1.7} />
          </div>
          <div className="inspector-title-copy">
            <span className="eyebrow">{style.label}</span>
            <h2>{block.model}</h2>
            <p>
              {block.category}
              {block.based_on ? ` · ${block.based_on}` : ''}
            </p>
          </div>
        </div>
        <div className="inspector-badges">
          <span>
            ROW {selected.row + 1} · COL {selected.column + 1}
          </span>
          <span>#{block.model_id}</span>
          <span className="scene-badge">SCENE {sceneLetter(scene)}</span>
        </div>
      </header>

      <div className={`bypass-card ${block.bypass ? 'is-bypassed' : ''}`}>
        <div className="bypass-main">
          <div className="bypass-copy">
            <span className="eyebrow">当前场景旁路</span>
            <strong>{block.bypass ? '已旁路' : '启用中'}</strong>
            <p>只修改场景 {sceneLetter(scene)} 的旁路状态。</p>
          </div>
          <Tooltip
            label={`切换场景 ${sceneLetter(scene)} 的旁路`}
            multiline
            w={240}
            withArrow
          >
            <Switch
              checked={block.bypass}
              onChange={(event) => onToggleBypass(selected.row, selected.column, event.currentTarget.checked)}
              disabled={!interactive}
              color="orange"
              size="md"
              aria-label={`场景 ${sceneLetter(scene)} 旁路开关`}
            />
          </Tooltip>
        </div>
        <div className="mini-scenes" aria-label="八个场景的旁路状态">
          {block.bypass_scenes.map((flag, index) => (
            <Tooltip
              key={index}
              label={`场景 ${sceneLetter(index)}：${flag ? '旁路' : '启用'}`}
              withArrow
              openDelay={180}
            >
              <span
                className={`mini-scene ${flag ? 'is-bypassed' : ''} ${index === scene ? 'is-current' : ''}`}
              >
                <em>{sceneLetter(index)}</em>
                <i aria-hidden="true" />
              </span>
            </Tooltip>
          ))}
        </div>
      </div>

      <Tabs
        value={tab}
        onChange={(value) => setTab(value ?? 'params')}
        className="inspector-tabs"
        classNames={{
          list: 'inspector-tabs-list',
          tab: 'inspector-tab',
          panel: 'inspector-tab-panel',
        }}
      >
        <Tabs.List grow>
          <Tabs.Tab value="params" leftSection={<IconAdjustmentsHorizontal size={15} />}>
            参数
            <span className="tab-count">{shownParameters ? shownParameters.length : '…'}</span>
          </Tabs.Tab>
          <Tabs.Tab value="scenes" leftSection={<IconRoute size={15} />}>
            场景值
          </Tabs.Tab>
        </Tabs.List>

        <Tabs.Panel value="params">
          <div className="inspector-scroll-wrap">
            <ScrollArea className="inspector-scroll" type="auto" offsetScrollbars>
              <div className="param-list">
                {loading && !shownParameters && <ParameterSkeleton />}

                {!loading && paramsError && (
                  <Alert
                    color="red"
                    variant="light"
                    icon={<IconAlertTriangle size={18} />}
                    title="参数读取失败"
                    className="inspector-alert"
                  >
                    <p>{paramsError}</p>
                    <Button
                      size="compact-sm"
                      variant="light"
                      color="red"
                      leftSection={<IconRefresh size={14} />}
                      onClick={onRetry}
                    >
                      重试读取
                    </Button>
                  </Alert>
                )}

                {!loading && !paramsError && shownParameters && shownParameters.length === 0 && (
                  <div className="param-empty">
                    <strong>该模块没有可显示的参数</strong>
                    <p>设备返回的参数列表为空。</p>
                  </div>
                )}

                {!loading && !paramsError && shownParameters && sceneParams.length > 0 && (
                  <div className="param-list-hint">
                    松开滑条或按 Enter 提交 · 当前场景 {sceneLetter(scene)}
                  </div>
                )}

                {!loading &&
                  !paramsError &&
                  sceneParams.map((param) => (
                    <ParameterControl
                      key={param.id}
                      param={param}
                      scene={scene}
                      disabled={!interactive}
                      pending={busyParamId === param.id}
                      onCommit={(target, kind, value) => onCommit(cell, target, kind, value)}
                    />
                  ))}

                {!loading && !paramsError && hiddenParams.length > 0 && (
                  <details className="hidden-params">
                    <summary>
                      隐藏参数 <span>{hiddenParams.length}</span>
                    </summary>
                    <p className="hidden-params-note">设备返回、但在模型目录中标记为隐藏的参数。</p>
                    <div className="hidden-params-list">
                      {hiddenParams.map((param) => (
                        <ParameterControl
                          key={param.id}
                          param={param}
                          scene={scene}
                          disabled={!interactive}
                          pending={busyParamId === param.id}
                          onCommit={(target, kind, value) => onCommit(cell, target, kind, value)}
                        />
                      ))}
                    </div>
                  </details>
                )}
              </div>
            </ScrollArea>
          </div>
        </Tabs.Panel>

        <Tabs.Panel value="scenes">
          <div className="inspector-scroll-wrap">
            <ScrollArea className="inspector-scroll" type="auto" offsetScrollbars>
              <div className="scene-values-panel">
                {loading && !shownParameters && <ParameterSkeleton />}
                {!loading && paramsError && (
                  <Alert
                    color="red"
                    variant="light"
                    icon={<IconAlertTriangle size={18} />}
                    title="参数读取失败"
                    className="inspector-alert"
                  >
                    <p>{paramsError}</p>
                    <Button size="compact-sm" variant="light" color="red" onClick={onRetry}>
                      重试读取
                    </Button>
                  </Alert>
                )}
                {!loading && !paramsError && shownParameters && (
                  <SceneValuesTable parameters={shownParameters} scene={scene} />
                )}
              </div>
            </ScrollArea>
          </div>
        </Tabs.Panel>
      </Tabs>

      <footer className="inspector-foot">
        {session.dirty && (
          <span className="foot-dirty">
            <i aria-hidden="true" />
            有未保存修改
          </span>
        )}
        <p>
          <IconInfoCircle size={14} />
          {session.demo
            ? '离线演示：修改只保存在内存，刷新或断开后重置。'
            : `修改已写入设备工作预设，尚未保存。${
                session.snapshot_path ? ' 修改前快照已保留。' : ''
              }`}
        </p>
      </footer>
    </aside>
  );
}
