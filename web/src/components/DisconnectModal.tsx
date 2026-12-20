import { Button, Modal } from '@mantine/core';
import { IconAlertTriangle, IconUnlink } from '@tabler/icons-react';

interface DisconnectModalProps {
  opened: boolean;
  dirty: boolean;
  demo: boolean;
  snapshotPath: string | null;
  busy: boolean;
  onClose: () => void;
  onConfirm: () => void;
}

const MODAL_OVERLAY = { backgroundOpacity: 0.72, blur: 5 };

export function DisconnectModal({
  opened,
  dirty,
  demo,
  snapshotPath,
  busy,
  onClose,
  onConfirm,
}: DisconnectModalProps) {
  return (
    <Modal
      opened={opened}
      onClose={() => {
        if (!busy) onClose();
      }}
      centered
      size={500}
      overlayProps={MODAL_OVERLAY}
      classNames={{ content: 'qc-modal-content', body: 'qc-modal-body', header: 'qc-modal-header' }}
      title={
        <div className="modal-title-block">
          <span className="eyebrow">断开连接</span>
          <strong>{dirty ? '有未保存的修改' : '断开连接？'}</strong>
        </div>
      }
    >
      <div className="disconnect-body">
        <div className="confirm-icon" aria-hidden="true">
          <IconAlertTriangle size={22} />
        </div>
        <div>
          <p>
            {dirty
              ? demo
                ? '演示数据有未保存的修改，断开后会重置。'
                : '当前预设已修改但未保存，断开后这些修改不会保留。'
              : '断开后返回未连接状态。'}
          </p>
          {!demo && dirty && snapshotPath && (
            <p className="confirm-snapshot">
              修改前快照：<code>{snapshotPath}</code>
            </p>
          )}
        </div>
      </div>
      <div className="modal-actions">
        <div />
        <div className="modal-actions-right">
          <Button variant="default" color="gray" disabled={busy} onClick={onClose}>
            继续编辑
          </Button>
          <Button
            color="red"
            variant="filled"
            leftSection={<IconUnlink size={16} />}
            loading={busy}
            onClick={onConfirm}
          >
            {dirty ? '放弃修改并断开' : '断开连接'}
          </Button>
        </div>
      </div>
    </Modal>
  );
}
