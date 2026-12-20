import { useState } from 'react';
import { ActionIcon } from '@mantine/core';
import {
  IconAlertTriangle,
  IconCircleCheck,
  IconInfoCircle,
  IconX,
} from '@tabler/icons-react';
import { TopBar } from './components/TopBar';
import { Sidebar } from './components/Sidebar';
import { WorkspaceState } from './components/WorkspaceState';
import { SignalChain } from './components/SignalChain';
import { SceneDeck } from './components/SceneDeck';
import { Inspector } from './components/Inspector';
import { ConnectModal } from './components/ConnectModal';
import { DisconnectModal } from './components/DisconnectModal';
import { ModelModal } from './components/ModelModal';
import { useController } from './useController';
import type { CatalogItem } from './types';

export function App() {
  const controller = useController();
  const [connectOpen, setConnectOpen] = useState(false);
  const [disconnectOpen, setDisconnectOpen] = useState(false);
  const [detailModel, setDetailModel] = useState<CatalogItem | null>(null);
  const [sidebarOpen, setSidebarOpen] = useState(false);

  const {
    session,
    preset,
    selected,
    parameters,
    paramsScene,
    paramsLoading,
    paramsError,
    busy,
    busyParamId,
    interactive,
    toast,
    dismissToast,
    connect,
    disconnect,
    refresh,
    selectCell,
    retryParams,
    switchScene,
    toggleBypass,
    commitParameter,
  } = controller;

  const connected = session.state === 'connected' && preset !== null;
  const shownPreset = connected ? preset : null;

  const startDemo = () => {
    setConnectOpen(false);
    setSidebarOpen(false);
    void connect('demo');
  };

  const requestDisconnect = () => {
    if (session.dirty) {
      setDisconnectOpen(true);
    } else {
      void disconnect();
    }
  };

  const confirmDisconnect = () => {
    setDisconnectOpen(false);
    void disconnect();
  };

  const handleReset = () => {
    void disconnect();
  };

  const toastIcon =
    toast?.kind === 'success' ? (
      <IconCircleCheck size={18} />
    ) : toast?.kind === 'error' ? (
      <IconAlertTriangle size={18} />
    ) : (
      <IconInfoCircle size={18} />
    );

  return (
    <div
      className="app"
      data-state={session.state}
      data-mode={session.mode ?? 'none'}
      data-demo={session.demo ? 'true' : 'false'}
    >
      <TopBar
        session={session}
        preset={preset}
        busy={busy}
        onConnect={() => setConnectOpen(true)}
        onDemo={startDemo}
        onDisconnect={requestDisconnect}
        onRefresh={() => void refresh()}
        onOpenSidebar={() => setSidebarOpen(true)}
      />

      <div className={`sidebar-shell ${sidebarOpen ? 'is-open' : ''}`}>
        <Sidebar
          session={session}
          preset={shownPreset}
          onSelectModel={(model) => setDetailModel(model)}
          onClose={() => setSidebarOpen(false)}
        />
      </div>
      {sidebarOpen && (
        <button
          type="button"
          className="sidebar-backdrop"
          aria-label="关闭侧栏"
          onClick={() => setSidebarOpen(false)}
        />
      )}

      <main className="workspace" id="main-workspace">
        {connected && preset ? (
          <SignalChain
            preset={preset}
            selected={selected}
            interactive={interactive}
            busy={busy}
            onSelect={selectCell}
          />
        ) : (
          <WorkspaceState
            state={session.state}
            mode={session.mode}
            error={session.error}
            snapshotPath={session.snapshot_path}
            dirty={session.dirty}
            busy={busy}
            onConnect={() => setConnectOpen(true)}
            onDemo={startDemo}
            onReset={handleReset}
          />
        )}
      </main>

      <SceneDeck
        preset={shownPreset}
        interactive={interactive}
        busy={busy}
        onSwitch={(scene) => void switchScene(scene)}
      />

      <Inspector
        preset={preset}
        session={session}
        selected={selected}
        parameters={parameters}
        paramsScene={paramsScene}
        paramsLoading={paramsLoading}
        paramsError={paramsError}
        busyParamId={busyParamId}
        interactive={interactive}
        onToggleBypass={(row, column, bypassed) => void toggleBypass(row, column, bypassed)}
        onCommit={(cell, param, kind, value) => commitParameter(cell, param, kind, value)}
        onRetry={retryParams}
      />

      <ConnectModal
        opened={connectOpen}
        onClose={() => setConnectOpen(false)}
        onDeviceConnect={(deviceId) => connect('device', deviceId)}
        onDemo={startDemo}
      />

      <DisconnectModal
        opened={disconnectOpen}
        dirty={session.dirty}
        demo={session.demo}
        snapshotPath={session.snapshot_path}
        busy={busy === 'disconnect'}
        onClose={() => setDisconnectOpen(false)}
        onConfirm={confirmDisconnect}
      />

      <ModelModal model={detailModel} onClose={() => setDetailModel(null)} />

      {toast && (
        <div className={`toast toast-${toast.kind}`} role="status" aria-live="polite">
          <span className="toast-icon" aria-hidden="true">
            {toastIcon}
          </span>
          <span className="toast-text">{toast.text}</span>
          <ActionIcon
            variant="subtle"
            color="gray"
            size="sm"
            aria-label="关闭提示"
            onClick={dismissToast}
          >
            <IconX size={14} />
          </ActionIcon>
        </div>
      )}
    </div>
  );
}
