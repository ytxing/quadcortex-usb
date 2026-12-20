import { Button } from '@mantine/core';
import {
  IconAlertTriangle,
  IconArrowRight,
  IconFlask,
  IconPlugConnected,
  IconRefresh,
  IconRotateClockwise2,
  IconUsb,
} from '@tabler/icons-react';
import type { ConnectionState, SessionMode } from '../types';

interface WorkspaceStateProps {
  state: ConnectionState;
  mode: SessionMode | null;
  error: string | null;
  snapshotPath: string | null;
  dirty: boolean;
  busy: string | null;
  onConnect: () => void;
  onDemo: () => void;
  onReset: () => void;
}

export function WorkspaceState({
  state,
  mode,
  error,
  snapshotPath,
  dirty,
  busy,
  onConnect,
  onDemo,
  onReset,
}: WorkspaceStateProps) {
  if (state === 'connecting') {
    return (
      <section className="state-panel state-connecting" aria-live="polite">
        <div className="connecting-visual" aria-hidden="true">
          <div className="connecting-ring" />
          <IconUsb size={30} stroke={1.5} />
        </div>
        <p className="eyebrow">连接中</p>
        <h1>{mode === 'demo' ? '正在载入演示数据' : '正在连接设备'}</h1>
        <p className="state-copy">
          {mode === 'demo'
            ? '演示数据只保存在内存中。'
            : '正在读取当前预设，不写入设备。'}
        </p>
      </section>
    );
  }

  if (state === 'error') {
    return (
      <section className="state-panel state-error" role="alert">
        <div className="error-glyph" aria-hidden="true">
          <IconAlertTriangle size={30} stroke={1.6} />
        </div>
        <p className="eyebrow">会话出错</p>
        <h1>连接已中断</h1>
        <p className="state-copy error-copy">{error || '设备会话出错。'}</p>
        {(dirty || snapshotPath) && (
          <div className="error-recovery-note">
            {dirty && <span>工作预设可能有未保存的修改，本界面不能保存。</span>}
            {snapshotPath && (
              <span>
                修改前快照：<code>{snapshotPath}</code>
              </span>
            )}
          </div>
        )}
        <div className="state-actions">
          <Button
            size="md"
            leftSection={<IconRotateClockwise2 size={18} />}
            onClick={onConnect}
            disabled={busy !== null}
          >
            重新连接
          </Button>
          <Button
            size="md"
            variant="light"
            color="gray"
            leftSection={<IconFlask size={17} />}
            onClick={onDemo}
            disabled={busy !== null}
          >
            使用离线演示
          </Button>
          <Button
            size="md"
            variant="subtle"
            color="gray"
            leftSection={<IconRefresh size={16} />}
            onClick={onReset}
            disabled={busy !== null}
          >
            重置状态
          </Button>
        </div>
      </section>
    );
  }

  return (
    <section className="state-panel state-idle">
      <p className="eyebrow">未连接</p>
      <h1>未连接 Quad Cortex</h1>
      <p className="state-copy">
        连接后可查看当前预设、场景和参数。没有设备时可以使用离线演示。
      </p>

      <div className="state-actions">
        <Button
          className="idle-primary"
          size="lg"
          leftSection={<IconPlugConnected size={20} />}
          rightSection={<IconArrowRight size={18} />}
          onClick={onConnect}
        >
          连接 Quad Cortex
        </Button>
        <Button
          className="idle-demo"
          size="lg"
          variant="outline"
          color="gray"
          leftSection={<IconFlask size={19} />}
          onClick={onDemo}
        >
          离线演示
          <span className="idle-demo-note">不连接 USB</span>
        </Button>
      </div>

      <p className="state-note">连接只读取当前预设。修改会写入设备工作预设但不保存，修改前自动创建快照。</p>
    </section>
  );
}
