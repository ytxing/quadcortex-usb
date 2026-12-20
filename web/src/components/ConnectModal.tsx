import { useEffect, useState } from 'react';
import { Alert, Button, Loader, Modal, Select } from '@mantine/core';
import {
  IconAlertTriangle,
  IconFlask,
  IconPlugConnected,
  IconRefresh,
  IconUsb,
} from '@tabler/icons-react';
import * as api from '../api';
import type { DeviceListItem } from '../types';
import type { TaskResult } from '../useController';

interface ConnectModalProps {
  opened: boolean;
  onClose: () => void;
  onDeviceConnect: (deviceId: string | null) => Promise<TaskResult<unknown>>;
  onDemo: () => void;
}

const MODAL_OVERLAY = { backgroundOpacity: 0.72, blur: 5 };

export function ConnectModal({ opened, onClose, onDeviceConnect, onDemo }: ConnectModalProps) {
  const [devices, setDevices] = useState<DeviceListItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [connecting, setConnecting] = useState(false);
  const [connectError, setConnectError] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    if (!opened) return undefined;
    const controller = new AbortController();
    setLoading(true);
    setLoadError(null);
    setConnectError(null);
    api
      .getDevices(controller.signal)
      .then((response) => {
        if (controller.signal.aborted) return;
        setDevices(response.devices);
        setLoadError(response.error);
        setSelectedId((current) => {
          if (current && response.devices.some((item) => item.device_id === current)) return current;
          return response.devices[0]?.device_id ?? null;
        });
      })
      .catch((error: unknown) => {
        if (controller.signal.aborted) return;
        if (error instanceof DOMException && error.name === 'AbortError') return;
        setLoadError(api.errorMessage(error));
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [opened, reloadKey]);

  const handleClose = () => {
    if (!connecting) onClose();
  };

  const handleConnect = async () => {
    if (!selectedId) return;
    setConnecting(true);
    setConnectError(null);
    const result = await onDeviceConnect(selectedId);
    setConnecting(false);
    if (result.ok) onClose();
    else setConnectError(result.error);
  };

  const single = devices.length === 1 ? devices[0] : null;
  const selected = devices.find((item) => item.device_id === selectedId) ?? null;

  return (
    <Modal
      opened={opened}
      onClose={handleClose}
      centered
      size={560}
      withCloseButton={!connecting}
      closeOnClickOutside={!connecting}
      closeOnEscape={!connecting}
      overlayProps={MODAL_OVERLAY}
      classNames={{ content: 'qc-modal-content', body: 'qc-modal-body', header: 'qc-modal-header' }}
      title={
        <div className="modal-title-block">
          <span className="eyebrow">连接设备</span>
          <strong>连接 Quad Cortex</strong>
        </div>
      }
    >
      <p className="modal-lead">选择要连接的设备。连接时只读取当前预设，不写入设备。</p>

      <div className="device-panel">
        <div className="device-panel-head">
          <span>
            <IconUsb size={15} /> USB 设备
          </span>
          <Button
            variant="subtle"
            size="compact-xs"
            color="gray"
            leftSection={<IconRefresh size={13} />}
            disabled={loading || connecting}
            onClick={() => setReloadKey((value) => value + 1)}
          >
            重新扫描
          </Button>
        </div>

        {loading ? (
          <div className="device-loading">
            <Loader size="sm" />
            <span>正在扫描 USB 设备…</span>
          </div>
        ) : devices.length === 0 ? (
          <div className="device-empty">
            <IconUsb size={24} stroke={1.4} />
            <strong>未发现 Quad Cortex</strong>
            <p>
              {loadError
                ? `扫描失败：${loadError}`
                : '请确认 USB 已连接，且没有其他程序占用设备。'}
            </p>
          </div>
        ) : single ? (
          <div className="device-card is-selected">
            <span className="device-radio is-on" aria-hidden="true" />
            <div className="device-card-copy">
              <strong>{single.model}</strong>
              <span>设备 ID {single.device_id}</span>
              {single.serial && <span>序列号 {single.serial}</span>}
            </div>
            <span className="device-ready">READY</span>
          </div>
        ) : (
          <div className="device-multi">
            <Select
              label="检测到多台设备，请选择"
              data={devices.map((item) => ({
                value: item.device_id,
                label: `${item.model} · ${item.device_id}`,
              }))}
              value={selectedId}
              onChange={setSelectedId}
              allowDeselect={false}
              disabled={connecting}
              comboboxProps={{ withinPortal: true }}
            />
            {selected && (
              <div className="device-card is-selected">
                <span className="device-radio is-on" aria-hidden="true" />
                <div className="device-card-copy">
                  <strong>{selected.model}</strong>
                  <span>设备 ID {selected.device_id}</span>
                  {selected.serial && <span>序列号 {selected.serial}</span>}
                </div>
                <span className="device-ready">READY</span>
              </div>
            )}
          </div>
        )}
      </div>

      {connectError && (
        <Alert
          color="red"
          variant="light"
          icon={<IconAlertTriangle size={17} />}
          title="连接失败"
          className="modal-alert"
        >
          {connectError}
        </Alert>
      )}

      <div className="handshake-note">
        <span className="handshake-note-mark">i</span>
        <p>
          首次修改前会自动创建快照，顶栏显示“已快照”和“未保存”。修改写入设备工作预设，本界面不能保存。
        </p>
      </div>

      <div className="modal-actions">
        <Button
          variant="subtle"
          color="gray"
          leftSection={<IconFlask size={16} />}
          disabled={connecting}
          onClick={onDemo}
        >
          使用离线演示
        </Button>
        <div className="modal-actions-right">
          <Button variant="default" color="gray" disabled={connecting} onClick={handleClose}>
            取消
          </Button>
          <Button
            leftSection={<IconPlugConnected size={17} />}
            loading={connecting}
            disabled={!selectedId || loading}
            onClick={() => void handleConnect()}
          >
            连接并读取
          </Button>
        </div>
      </div>
    </Modal>
  );
}
