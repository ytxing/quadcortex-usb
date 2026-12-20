import type {
  BlockParamsRequest,
  BlockParamsResponse,
  BypassRequest,
  ByPassResponse,
  CatalogResponse,
  ConnectResponse,
  DevicesResponse,
  MetersView,
  ParamCommitResponse,
  PresetResponse,
  SceneRequest,
  SceneResponse,
  SessionView,
  SessionMode,
  WriteTarget,
} from './types';

export class ApiError extends Error {
  status: number;
  code: string | null;

  constructor(message: string, status: number, code: string | null = null) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
  }
}

interface RequestOptions {
  method?: 'GET' | 'POST';
  body?: unknown;
  signal?: AbortSignal;
}

async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const method = options.method ?? 'GET';
  const headers: Record<string, string> = { Accept: 'application/json' };
  if (method === 'POST') {
    headers['Content-Type'] = 'application/json';
    headers['X-QC-Web'] = '1';
  }
  let response: Response;
  try {
    response = await fetch(path, {
      method,
      headers,
      body: method === 'POST' ? JSON.stringify(options.body ?? {}) : undefined,
      signal: options.signal,
      cache: 'no-store',
      credentials: 'same-origin',
    });
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') {
      throw error;
    }
    throw new ApiError('无法连接本地服务，请确认服务仍在运行。', 0);
  }
  let payload: unknown = null;
  try {
    payload = await response.json();
  } catch {
    payload = null;
  }
  if (!response.ok) {
    const message =
      payload && typeof payload === 'object' && 'error' in payload && typeof payload.error === 'string'
        ? payload.error
        : `请求失败（HTTP ${response.status}）`;
    const code =
      payload && typeof payload === 'object' && 'code' in payload && typeof payload.code === 'string'
        ? payload.code
        : null;
    throw new ApiError(message, response.status, code);
  }
  return payload as T;
}

export function getSession(signal?: AbortSignal): Promise<SessionView> {
  return request<SessionView>('/api/session', { signal });
}

export function getDevices(signal?: AbortSignal): Promise<DevicesResponse> {
  return request<DevicesResponse>('/api/devices', { signal });
}

export function getMeters(signal?: AbortSignal): Promise<MetersView> {
  return request<MetersView>('/api/meters', { signal });
}

export function getPreset(signal?: AbortSignal): Promise<PresetResponse> {
  return request<PresetResponse>('/api/preset', { signal });
}

export function getBlockParams(row: number, column: number, signal?: AbortSignal): Promise<BlockParamsResponse> {
  return request<BlockParamsResponse>(`/api/preset/blocks/${row}/${column}/params`, { signal });
}

export function getCatalog(
  query: string,
  category: string,
  limit = 60,
  signal?: AbortSignal,
): Promise<CatalogResponse> {
  const params = new URLSearchParams();
  if (query.trim()) params.set('q', query.trim());
  if (category) params.set('category', category);
  params.set('limit', String(limit));
  return request<CatalogResponse>(`/api/catalog?${params.toString()}`, { signal });
}

export function connect(mode: SessionMode, deviceId?: string | null): Promise<ConnectResponse> {
  const body: { mode: SessionMode; device_id?: string } = { mode };
  if (mode === 'device' && deviceId) body.device_id = deviceId;
  return request<ConnectResponse>('/api/connect', { method: 'POST', body });
}

export function disconnect(): Promise<SessionView> {
  return request<SessionView>('/api/disconnect', { method: 'POST', body: {} });
}

export function setScene(scene: number, target: WriteTarget): Promise<SceneResponse> {
  const body: SceneRequest = { scene, target };
  return request<SceneResponse>('/api/scene', { method: 'POST', body });
}

export function setBypass(
  row: number,
  column: number,
  bypassed: boolean,
  target: WriteTarget,
): Promise<ByPassResponse> {
  const body: BypassRequest = { row, column, bypassed, target };
  return request<ByPassResponse>('/api/bypass', { method: 'POST', body });
}

export function setParameter(payload: BlockParamsRequest): Promise<ParamCommitResponse> {
  return request<ParamCommitResponse>('/api/param', { method: 'POST', body: payload });
}

export function errorMessage(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  if (error instanceof Error) return error.message || '发生未知错误';
  return String(error);
}
