import { useEffect, useState } from 'react';
import { ActionIcon, Button, ScrollArea, Select, TextInput } from '@mantine/core';
import {
  IconBook2,
  IconFlask,
  IconRefresh,
  IconSearch,
  IconUsb,
  IconX,
} from '@tabler/icons-react';
import * as api from '../api';
import type { CatalogItem, CatalogResponse, PresetView, SessionView } from '../types';
import { categoryStyle, CATEGORY_FILTERS } from '../catalogStyle';
import { formatNumber, positionLabel, sceneLetter, sceneTitle } from '../format';

interface SidebarProps {
  session: SessionView;
  preset: PresetView | null;
  onSelectModel: (model: CatalogItem) => void;
  onClose: () => void;
}

export function Sidebar({ session, preset, onSelectModel, onClose }: SidebarProps) {
  const [query, setQuery] = useState('');
  const [category, setCategory] = useState('');
  const [catalog, setCatalog] = useState<CatalogResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    const timer = window.setTimeout(
      () => {
        setLoading(true);
        setError(null);
        api
          .getCatalog(query, category, 60, controller.signal)
          .then((response) => {
            if (controller.signal.aborted) return;
            setCatalog(response);
            setError(null);
          })
          .catch((reason: unknown) => {
            if (controller.signal.aborted) return;
            if (reason instanceof DOMException && reason.name === 'AbortError') return;
            setError(api.errorMessage(reason));
          })
          .finally(() => {
            if (!controller.signal.aborted) setLoading(false);
          });
      },
      query || category ? 220 : 0,
    );
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [query, category, reloadKey, session.connected_at]);

  const connected = session.state === 'connected';
  const hasPreset = connected && preset !== null;
  const items = catalog?.items ?? [];

  return (
    <aside className="sidebar" aria-label="当前预设与模型目录">
      <div className="sidebar-mobile-head">
        <span>预设与模型</span>
        <ActionIcon variant="subtle" color="gray" aria-label="关闭侧栏" onClick={onClose}>
          <IconX size={18} />
        </ActionIcon>
      </div>

      <section className="preset-card">
        {hasPreset && preset ? (
          <>
            <div className="preset-card-top">
              <span className="eyebrow">当前预设</span>
              <div className="preset-card-flags">
                {session.demo && (
                  <span className="mini-flag demo">
                    <IconFlask size={11} /> DEMO
                  </span>
                )}
                {session.dirty && <span className="mini-flag dirty">未保存</span>}
              </div>
            </div>
            <h2 className="preset-name">{preset.name}</h2>
            <dl className="preset-meta">
              <div>
                <dt>当前场景</dt>
                <dd>
                  <span className="meta-scene-letter">{sceneLetter(preset.scene)}</span>
                  {sceneTitle(preset.scene_labels, preset.scene)}
                </dd>
              </div>
              <div>
                <dt>Tempo</dt>
                <dd>{preset.tempo !== null ? `${formatNumber(preset.tempo, 1)} BPM` : '—'}</dd>
              </div>
              <div>
                <dt>位置</dt>
                <dd>{positionLabel(preset.position)}</dd>
              </div>
              <div>
                <dt>模块</dt>
                <dd>
                  {preset.block_count} / 32
                  <span className="meta-dim"> · 4×8</span>
                </dd>
              </div>
            </dl>
            <div className="preset-device-line">
              {session.demo ? (
                <>
                  <IconFlask size={14} /> 离线演示 · 数据仅在内存
                </>
              ) : (
                <>
                  <IconUsb size={14} />
                  {session.device?.name || 'Quad Cortex'}
                  {session.device?.firmware ? ` · CorOS ${session.device.firmware}` : ''}
                </>
              )}
            </div>
          </>
        ) : (
          <>
            <div className="preset-card-top">
              <span className="eyebrow">当前预设</span>
            </div>
            <div className="preset-ghost">
              <span className="preset-ghost-mark" aria-hidden="true">
                {session.state === 'connecting' ? '…' : '∅'}
              </span>
              <strong>
                {session.state === 'connecting'
                  ? session.demo
                    ? '正在载入演示数据'
                    : '正在读取当前预设'
                  : session.state === 'error'
                    ? '会话出错'
                    : '未载入预设'}
              </strong>
              <p>连接设备或进入离线演示后显示预设信息。</p>
            </div>
          </>
        )}
      </section>

      <section className="catalog-panel" aria-label="模型目录">
        <div className="section-head">
          <div>
            <span className="eyebrow">MODEL CATALOG</span>
            <h2>模型目录</h2>
          </div>
          <span className="catalog-count">{catalog ? `${catalog.total} 项` : '—'}</span>
        </div>

        <div className="catalog-filters">
          <TextInput
            aria-label="搜索模型目录"
            placeholder="搜索模型名或原型说明"
            value={query}
            onChange={(event) => setQuery(event.currentTarget.value)}
            leftSection={<IconSearch size={16} />}
            rightSection={
              query ? (
                <ActionIcon
                  variant="subtle"
                  color="gray"
                  size="sm"
                  aria-label="清空搜索"
                  onClick={() => setQuery('')}
                >
                  <IconX size={14} />
                </ActionIcon>
              ) : null
            }
            classNames={{ input: 'qc-input' }}
          />
          <Select
            aria-label="按分类筛选"
            data={CATEGORY_FILTERS}
            value={category}
            onChange={(value) => setCategory(value ?? '')}
            allowDeselect={false}
            maxDropdownHeight={320}
            comboboxProps={{ withinPortal: true }}
            classNames={{ input: 'qc-input' }}
          />
        </div>

        <div className="catalog-list-wrap">
          <ScrollArea className="catalog-scroll" type="auto" offsetScrollbars>
            <div className="catalog-list">
              {loading && items.length === 0 &&
                Array.from({ length: 8 }).map((_, index) => (
                  <div className="catalog-skeleton" key={index}>
                    <span className="skel skel-icon" />
                    <div>
                      <span className="skel skel-line" style={{ width: `${58 + (index % 3) * 12}%` }} />
                      <span className="skel skel-line short" />
                    </div>
                  </div>
                ))}

              {error && items.length === 0 && !loading && (
                <div className="catalog-message error" role="alert">
                  <strong>模型目录读取失败</strong>
                  <p>{error}</p>
                  <Button
                    size="compact-xs"
                    variant="light"
                    color="gray"
                    leftSection={<IconRefresh size={13} />}
                    onClick={() => setReloadKey((value) => value + 1)}
                  >
                    重试
                  </Button>
                </div>
              )}

              {!error && !loading && items.length === 0 && (
                <div className="catalog-message">
                  <IconBook2 size={24} stroke={1.4} />
                  <strong>没有匹配的模型</strong>
                  <p>换一个关键字，或选择“全部分类”。</p>
                </div>
              )}

              {items.map((item) => {
                const style = categoryStyle(item.category);
                const Icon = style.Icon;
                return (
                  <button
                    type="button"
                    className="catalog-item"
                    key={item.id}
                    onClick={() => onSelectModel(item)}
                    aria-label={`查看模型 ${item.name} 资料`}
                  >
                    <span className="catalog-icon" style={{ color: style.color, background: style.soft }}>
                      <Icon size={16} stroke={1.8} />
                    </span>
                    <span className="catalog-item-copy">
                      <strong>{item.name}</strong>
                      <em>{item.tm || item.category}</em>
                    </span>
                    <span className="catalog-item-meta">
                      <span className="cat-label" style={{ color: style.color }}>
                        {style.label}
                      </span>
                      <span>#{item.id}</span>
                    </span>
                  </button>
                );
              })}
              {loading && items.length > 0 && <div className="catalog-loading-line">正在刷新目录…</div>}
            </div>
          </ScrollArea>
        </div>

        {catalog && catalog.total > catalog.items.length && (
          <p className="catalog-more">
            已显示 {catalog.items.length} / {catalog.total} 项，搜索可缩小范围
          </p>
        )}
      </section>

      <footer className="sidebar-foot">
        <span>LOCAL ONLY · 127.0.0.1</span>
        <span>HTTP API · NO WEBUSB</span>
      </footer>
    </aside>
  );
}
