export type ConnectionState = 'disconnected' | 'connecting' | 'connected' | 'error';
export type SessionMode = 'device' | 'demo';

export interface DeviceView {
  device_id: string | null;
  name: string;
  firmware: string | null;
  protocol: string | null;
}

export interface SessionView {
  state: ConnectionState;
  mode: SessionMode | null;
  error: string | null;
  dirty: boolean;
  snapshot_path: string | null;
  device: DeviceView | null;
  connected_at: string | null;
  demo: boolean;
}

export interface PositionView {
  index: number | null;
  folder_key: string | null;
  is_factory: boolean;
  is_downloads: boolean;
  is_plugin: boolean;
  downloads_key: string | null;
  plugin_key: string | null;
}

export interface BlockView {
  revision?: number;
  row: number;
  column: number;
  model: string;
  model_id: number;
  category: string;
  category_id: number | null;
  based_on: string;
  bypass: boolean;
  scene_mode: boolean;
  bypass_scenes: boolean[];
}

export interface RoutingRow {
  row: number;
  input_id: number;
  input: string;
  output_id: number;
  output: string;
  incoming_from: number[];
  split_start: number | null;
  split_end: number | null;
  split_branch: boolean;
  has_blocks: boolean;
  /** True when the SDK exposes a complete port route (including Next Row feeds). */
  active: boolean;
}

export interface InputLevelView {
  row: number;
  port_id: number;
  port: string;
  gain_db: number | null;
  gain_min: number | null;
  gain_max: number | null;
  gain_raw: number | null;
  gate_bypass: boolean | null;
  noise_reduction: number | null;
}

export interface OutputLevelView {
  row: number;
  port_id: number;
  port: string;
  volume_db: number | null;
  volume_min: number | null;
  volume_max: number | null;
  volume_raw: number | null;
  pan: number | null;
  mute: boolean | null;
  solo: boolean | null;
}

export interface IoLevelsView {
  inputs: InputLevelView[];
  outputs: OutputLevelView[];
}

export interface MetersView {
  active: boolean;
  simulated: boolean;
  subscribed: boolean;
  age_ms: number | null;
  fields: Record<string, number>;
  peak: Record<string, number>;
}

export interface PresetView {
  mode: SessionMode;
  name: string;
  hash: number | null;
  position: PositionView | null;
  tempo: number | null;
  scene: number;
  default_scene: number;
  scene_labels: string[];
  scene_colors: number[];
  blocks: (BlockView | null)[][];
  routing: RoutingRow[];
  io_levels: IoLevelsView;
  block_count: number;
}

export type ParameterType = 'continuous' | 'options' | 'readonly';
export type ValueKind = 'display' | 'raw' | 'int' | 'option' | 'text_option' | 'none';

export interface ParameterOption {
  label: string;
  value: number;
}

export interface ParameterView {
  id: number;
  name: string;
  type: ParameterType;
  value_kind: ValueKind;
  current: number | string | null;
  min: number | null;
  max: number | null;
  unit: string;
  options: ParameterOption[] | null;
  scene_values: (number | string | null)[];
  scene_mode: boolean;
  editable: boolean;
  readonly_reason: string | null;
  hidden: boolean;
  conversion_error: string | null;
  step: number | null;
  precision: number | null;
}

export interface BlockParamsResponse {
  row: number;
  column: number;
  scene: number;
  model_id: number;
  model: string;
  parameters: ParameterView[];
}

export interface PresetIdentity {
  name: string;
  hash: number | null;
  position: PositionView | null;
}

/** Page-observed target; the backend rejects stale writes with 409 target_changed. */
export interface WriteTarget {
  scene: number;
  row: number | null;
  column: number | null;
  model_id: number | null;
  preset: PresetIdentity;
}

export interface BlockParamsRequest {
  row: number;
  column: number;
  param: number;
  value: { kind: ValueKind; value: number };
  target: WriteTarget;
}

export interface SceneRequest {
  scene: number;
  target: WriteTarget;
}

export interface BypassRequest {
  row: number;
  column: number;
  bypassed: boolean;
  target: WriteTarget;
}

export interface CatalogItem {
  id: number;
  name: string;
  tm: string;
  category: string;
  category_id: number | null;
  param_count: number;
}

export interface CatalogCategory {
  id: number;
  name: string;
  count: number;
}

export interface CatalogResponse {
  items: CatalogItem[];
  total: number;
  limit: number;
  categories: CatalogCategory[];
}

export interface DeviceListItem {
  device_id: string;
  model: string;
  serial: string | null;
}

export interface DevicesResponse {
  devices: DeviceListItem[];
  error: string | null;
}

export interface ConnectResponse {
  session: SessionView;
  preset: PresetView;
}

export interface PresetResponse {
  preset: PresetView;
}

export interface SceneResponse {
  preset: PresetView;
  session: SessionView;
}

export interface ByPassResponse {
  preset: PresetView;
  session: SessionView;
}

export interface ParamCommitResponse {
  parameters: ParameterView[];
  parameter: ParameterView | null;
  session: SessionView;
}
