import { Modal } from '@mantine/core';
import { IconBook2, IconCpu } from '@tabler/icons-react';
import type { CatalogItem } from '../types';
import { categoryStyle, categoryVars } from '../catalogStyle';

interface ModelModalProps {
  model: CatalogItem | null;
  onClose: () => void;
}

const MODAL_OVERLAY = { backgroundOpacity: 0.72, blur: 5 };

export function ModelModal({ model, onClose }: ModelModalProps) {
  const style = categoryStyle(model?.category ?? '');
  const Icon = style.Icon;
  return (
    <Modal
      opened={model !== null}
      onClose={onClose}
      centered
      size={520}
      overlayProps={MODAL_OVERLAY}
      classNames={{ content: 'qc-modal-content', body: 'qc-modal-body', header: 'qc-modal-header' }}
      title={
        <div className="modal-title-block">
          <span className="eyebrow">模型目录</span>
          <strong>模型资料</strong>
        </div>
      }
    >
      {model && (
        <div className="model-detail" style={categoryVars(style)}>
          <div className="model-detail-head">
            <div className="model-detail-icon">
              <Icon size={26} stroke={1.6} />
            </div>
            <div>
              <h3>{model.name}</h3>
              <p className="model-detail-tm">{model.tm || '无原型说明'}</p>
            </div>
          </div>
          <dl className="model-detail-grid">
            <div>
              <dt>分类</dt>
              <dd>
                <span className="cat-dot" />
                {model.category || '未知类别'}
              </dd>
            </div>
            <div>
              <dt>模型 ID</dt>
              <dd>#{model.id}</dd>
            </div>
            <div>
              <dt>目录参数数</dt>
              <dd>{model.param_count}</dd>
            </div>
            <div>
              <dt>数据来源</dt>
              <dd>{model.id && model.id > 0 ? 'SDK 模型目录' : '未知'}</dd>
            </div>
          </dl>
          <div className="model-detail-note">
            <IconBook2 size={16} />
            <p>这里只查看模型资料，不能在网页中添加或删除模块。参数以设备实际返回为准。</p>
          </div>
          <div className="model-detail-foot">
            <span>
              <IconCpu size={14} /> 只读
            </span>
            <span>{model.id ? `MODEL #${model.id}` : ''}</span>
          </div>
        </div>
      )}
    </Modal>
  );
}
