import { ActionIcon, Button, Loader, Tooltip } from '@mantine/core';
import {
  IconAlertTriangle,
  IconFlask,
  IconMenu2,
  IconPlugConnected,
  IconRefresh,
  IconUnlink,
  IconUsb,
} from '@tabler/icons-react';
import type { PresetView, SessionView } from '../types';
import { sceneLetter, sceneTitle } from '../format';

interface TopBarProps {
  session: SessionView;
  preset: PresetView | null;
  busy: string | null;
  onConnect: () => void;
  onDemo: () => void;
  onDisconnect: () => void;
  onRefresh: () => void;
  onOpenSidebar: () => void;
}

function BrandMark() {
  return (
    <svg className="brand-mark" viewBox="0 0 36 36" aria-hidden="true">
      <rect x="1" y="1" width="34" height="34" rx="9" className="brand-mark-bg" />
      <path d="M8 11.5h7.5M8 18h20M20.5 24.5H28" className="brand-mark-line" />
      <circle cx="18" cy="11.5" r="2" className="brand-mark-node" />
      <circle cx="11" cy="24.5" r="2" className="brand-mark-node dim" />
      <circle cx="20" cy="18" r="2.6" className="brand-mark-node hot" />
    </svg>
  );
}

export function TopBar({
  session,
  preset,
  busy,
  onConnect,
  onDemo,
  onDisconnect,
  onRefresh,
  onOpenSidebar,
}: TopBarProps) {
  const state = session.state;
  const connected = state === 'connected';
  const stateLabel =
    state === 'disconnected'
      ? '未连接'
      : state === 'connecting'
        ? '连接中'
        : state === 'error'
          ? '会话出错'
          : session.demo
            ? '离线演示'
            : '已连接';

  return (
    <header className="topbar">
      <div className="topbar-brand">
        <ActionIcon
          className="menu-toggle"
          variant="subtle"
          color="gray"
          aria-label="打开预设与模型侧栏"
          onClick={onOpenSidebar}
        >
          <IconMenu2 size={20} />
        </ActionIcon>
        <BrandMark />
        <div className="brand-copy">
          <span className="brand-name">GRID CONTROL</span>
          <span className="brand-sub">QUAD CORTEX · USB DESK</span>
        </div>
      </div>

      <div className="topbar-current" aria-live="polite">
        {connected && preset ? (
          <>
            <span className="top-current-label">当前预设</span>
            <strong className="top-current-name">{preset.name}</strong>
            <span className="top-current-scene">
              {sceneLetter(preset.scene)} · {sceneTitle(preset.scene_labels, preset.scene)}
            </span>
          </>
        ) : (
          <>
            <span className="top-current-label">未连接</span>
            <span className="top-current-idle">
              {state === 'connecting'
                ? session.demo
                  ? '正在载入演示数据'
                  : '正在连接设备'
                : '连接设备或进入离线演示'}
            </span>
          </>
        )}
      </div>

      <div className="topbar-actions">
        <div className={`status-pill state-${state} ${session.demo ? 'is-demo' : ''}`}>
          {state === 'connecting' ? (
            <Loader size={12} color="currentColor" />
          ) : state === 'error' ? (
            <IconAlertTriangle size={13} />
          ) : (
            <span className="status-dot" />
          )}
          <span>{stateLabel}</span>
        </div>

        {connected && session.demo && (
          <span className="demo-chip">
            <IconFlask size={13} />
            DEMO
          </span>
        )}

        {connected && session.dirty && (
          <Tooltip
            label={
              session.demo
                ? '演示数据已修改，断开或刷新后重置。'
                : '当前预设已修改，尚未保存。'
            }
            multiline
            w={270}
            withArrow
          >
            <span className="unsaved-pill">
              <span className="unsaved-dot" />
              未保存
            </span>
          </Tooltip>
        )}

        {connected && session.snapshot_path && (
          <Tooltip
            label={`修改前快照：${session.snapshot_path}`}
            multiline
            w={340}
            withArrow
          >
            <span className="snapshot-pill">
              <IconUsb size={13} />
              已快照
            </span>
          </Tooltip>
        )}

        <div className="topbar-buttons">
          {connected && (
            <>
              <Tooltip label="重新读取当前预设" withArrow>
                <ActionIcon
                  className="top-icon-btn"
                  variant="subtle"
                  aria-label="刷新当前预设"
                  disabled={busy !== null}
                  onClick={onRefresh}
                >
                  {busy === 'refresh' ? <Loader size={16} color="currentColor" /> : <IconRefresh size={18} />}
                </ActionIcon>
              </Tooltip>
              <Button
                className="top-action-btn"
                variant="subtle"
                size="xs"
                leftSection={<IconUnlink size={15} />}
                disabled={busy !== null}
                onClick={onDisconnect}
              >
                断开
              </Button>
            </>
          )}
          {(state === 'disconnected' || state === 'error') && (
            <>
              <Button
                className="top-action-btn demo-btn"
                variant="subtle"
                size="xs"
                leftSection={<IconFlask size={15} />}
                onClick={onDemo}
              >
                离线演示
              </Button>
              <Button
                className="top-action-btn primary"
                size="xs"
                leftSection={<IconPlugConnected size={15} />}
                onClick={onConnect}
              >
                连接设备
              </Button>
            </>
          )}
          {state === 'connecting' && (
            <Button className="top-action-btn" size="xs" loading disabled>
              连接中
            </Button>
          )}
        </div>
      </div>
    </header>
  );
}
