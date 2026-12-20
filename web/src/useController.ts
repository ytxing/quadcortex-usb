import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import * as api from './api';
import { ApiError, errorMessage } from './api';
import type {
  ParameterView,
  PresetView,
  SessionMode,
  SessionView,
  ValueKind,
  WriteTarget,
} from './types';
import { sceneLetter, sceneTitle } from './format';

export interface Cell {
  row: number;
  column: number;
}

export interface ToastMessage {
  id: number;
  kind: 'success' | 'error' | 'info';
  text: string;
}

export type CommitResult = { ok: true } | { ok: false; error: string };
export type TaskResult<T> = { ok: true; data: T } | { ok: false; error: string };

const INITIAL_SESSION: SessionView = {
  state: 'disconnected',
  mode: null,
  error: null,
  dirty: false,
  snapshot_path: null,
  device: null,
  connected_at: null,
  demo: false,
};

function sameCell(left: Cell | null, right: Cell | null): boolean {
  return Boolean(left && right && left.row === right.row && left.column === right.column);
}

function firstBlock(preset: PresetView): Cell | null {
  for (let row = 0; row < preset.blocks.length; row += 1) {
    for (let column = 0; column < (preset.blocks[row]?.length ?? 0); column += 1) {
      if (preset.blocks[row][column]) return { row, column };
    }
  }
  return null;
}

function buildWriteTarget(preset: PresetView, cell: Cell | null): WriteTarget {
  const block = cell ? (preset.blocks[cell.row]?.[cell.column] ?? null) : null;
  return {
    scene: preset.scene,
    row: block && cell ? cell.row : null,
    column: block && cell ? cell.column : null,
    model_id: block ? block.model_id : null,
    preset: {
      name: preset.name,
      hash: preset.hash ?? null,
      position: preset.position,
    },
  };
}

function targetForCell(preset: PresetView, cell: Cell): WriteTarget | null {
  const block = preset.blocks[cell.row]?.[cell.column] ?? null;
  if (!block) return null;
  return {
    scene: preset.scene,
    row: cell.row,
    column: cell.column,
    model_id: block.model_id,
    preset: {
      name: preset.name,
      hash: preset.hash ?? null,
      position: preset.position,
    },
  };
}

function isTargetChanged(error: unknown): error is ApiError {
  return error instanceof ApiError && error.status === 409 && error.code === 'target_changed';
}

interface FetchParamsResult {
  ok: boolean;
  error?: string;
  sessionError?: boolean;
}

export function useController() {
  const [session, setSessionState] = useState<SessionView>(INITIAL_SESSION);
  const sessionRef = useRef<SessionView>(INITIAL_SESSION);
  const [preset, setPresetState] = useState<PresetView | null>(null);
  const presetRef = useRef<PresetView | null>(null);
  const [selected, setSelectedState] = useState<Cell | null>(null);
  const selectedRef = useRef<Cell | null>(null);
  const [parameters, setParametersState] = useState<ParameterView[] | null>(null);
  const [paramsScene, setParamsScene] = useState<number | null>(null);
  const [paramsLoading, setParamsLoading] = useState(false);
  const [paramsError, setParamsError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [toast, setToast] = useState<ToastMessage | null>(null);

  const queueRef = useRef<Promise<unknown>>(Promise.resolve());
  const queuedTasksRef = useRef(0);

  const updateSession = useCallback((next: SessionView) => {
    sessionRef.current = next;
    setSessionState(next);
  }, []);

  const updatePreset = useCallback((next: PresetView | null) => {
    presetRef.current = next;
    setPresetState(next);
  }, []);

  const updateSelected = useCallback((next: Cell | null) => {
    selectedRef.current = next;
    setSelectedState(next);
  }, []);

  const showToast = useCallback((kind: ToastMessage['kind'], text: string) => {
    setToast({ id: Date.now() + Math.random(), kind, text });
  }, []);

  const dismissToast = useCallback(() => setToast(null), []);

  useEffect(() => {
    if (!toast) return undefined;
    const timer = window.setTimeout(() => setToast(null), toast.kind === 'error' ? 5200 : 3400);
    return () => window.clearTimeout(timer);
  }, [toast]);

  const enqueue = useCallback(<T,>(task: () => Promise<T>): Promise<T> => {
    queuedTasksRef.current += 1;
    const run = queueRef.current.then(task, task).finally(() => {
      queuedTasksRef.current -= 1;
    });
    queueRef.current = run.then(
      () => undefined,
      () => undefined,
    );
    return run;
  }, []);

  const syncSession = useCallback(async (): Promise<SessionView | null> => {
    try {
      const next = await api.getSession();
      updateSession(next);
      return next;
    } catch {
      return null;
    }
  }, [updateSession]);

  const fetchParamsDirect = useCallback(
    async (cell: Cell): Promise<FetchParamsResult> => {
      if (!sameCell(selectedRef.current, cell)) return { ok: true };
      setParamsLoading(true);
      setParamsError(null);
      try {
        const response = await api.getBlockParams(cell.row, cell.column);
        if (sameCell(selectedRef.current, cell)) {
          setParametersState(response.parameters);
          setParamsScene(response.scene);
          setParamsError(null);
        }
        return { ok: true };
      } catch (error) {
        const message = errorMessage(error);
        if (sameCell(selectedRef.current, cell)) {
          setParamsError(message);
          setParametersState(null);
        }
        const refreshed = await syncSession();
        return { ok: false, error: message, sessionError: refreshed?.state === 'error' };
      } finally {
        if (sameCell(selectedRef.current, cell)) setParamsLoading(false);
      }
    },
    [syncSession],
  );

  /** Update the preset and reconcile selection; returns the cell to load. */
  const applyPreset = useCallback(
    (nextPreset: PresetView, desired: Cell | null): Cell | null => {
      presetRef.current = nextPreset;
      setPresetState(nextPreset);
      const candidate =
        desired && nextPreset.blocks[desired.row]?.[desired.column] ? desired : firstBlock(nextPreset);
      if (!sameCell(selectedRef.current, candidate)) {
        selectedRef.current = candidate;
        setSelectedState(candidate);
        setParametersState(null);
        setParamsScene(null);
        setParamsError(null);
        setParamsLoading(candidate !== null);
      }
      return candidate;
    },
    [],
  );

  /** A 409 target_changed is never replayed: refresh the view and tell the user. */
  const refreshAfterTargetChange = useCallback(
    async (reason: string): Promise<string> => {
      let refreshed = false;
      try {
        const response = await api.getPreset();
        const cell = applyPreset(response.preset, selectedRef.current);
        if (cell) {
          const result = await fetchParamsDirect(cell);
          refreshed = result.ok;
        } else {
          refreshed = true;
        }
      } catch {
        await syncSession();
      }
      return `${reason}${refreshed ? '已刷新当前预设，请重试。' : '自动刷新失败，请手动刷新后重试。'}`;
    },
    [applyPreset, fetchParamsDirect, syncSession],
  );

  const perform = useCallback(
    async <T,>(
      key: string,
      work: () => Promise<T>,
      messages?: { success?: (result: T) => string | null },
    ): Promise<TaskResult<T>> => {
      return enqueue(async () => {
        setBusy(key);
        try {
          const data = await work();
          const text = messages?.success?.(data);
          if (text) showToast('success', text);
          return { ok: true as const, data };
        } catch (error) {
          if (isTargetChanged(error)) {
            const message = await refreshAfterTargetChange(error.message);
            showToast('error', message);
            return { ok: false as const, error: message };
          }
          const message = errorMessage(error);
          await syncSession();
          showToast('error', message);
          return { ok: false as const, error: message };
        } finally {
          setBusy((current) => (current === key ? null : current));
        }
      });
    },
    [enqueue, refreshAfterTargetChange, showToast, syncSession],
  );

  const clearPresetState = useCallback(() => {
    updatePreset(null);
    updateSelected(null);
    setParametersState(null);
    setParamsScene(null);
    setParamsError(null);
    setParamsLoading(false);
  }, [updatePreset, updateSelected]);

  const connect = useCallback(
    async (mode: SessionMode, deviceId?: string | null): Promise<TaskResult<unknown>> => {
      if (sessionRef.current.state === 'connecting' || sessionRef.current.state === 'connected') {
        return { ok: false, error: '已有活动连接' };
      }
      updateSession({ ...INITIAL_SESSION, state: 'connecting', mode, demo: mode === 'demo' });
      return enqueue(async () => {
        setBusy('connect');
        try {
          const response = await api.connect(mode, deviceId);
          updateSession(response.session);
          const cell = applyPreset(response.preset, null);
          if (cell) await fetchParamsDirect(cell);
          showToast(
            'success',
            mode === 'demo'
              ? '已进入离线演示'
              : `已连接 ${response.session.device?.name || 'Quad Cortex'}`,
          );
          return { ok: true as const, data: response };
        } catch (error) {
          const message = errorMessage(error);
          const refreshed = await syncSession();
          if (!refreshed || refreshed.state !== 'error') {
            updateSession({ ...INITIAL_SESSION, state: 'error', error: message });
          }
          clearPresetState();
          showToast('error', message);
          return { ok: false as const, error: message };
        } finally {
          setBusy((current) => (current === 'connect' ? null : current));
        }
      });
    },
    [applyPreset, clearPresetState, enqueue, fetchParamsDirect, showToast, syncSession, updateSession],
  );

  const disconnect = useCallback(async (): Promise<TaskResult<SessionView>> => {
    return perform(
      'disconnect',
      async () => {
        const next = await api.disconnect();
        updateSession(next);
        clearPresetState();
        return next;
      },
      {
        success: (next) =>
          next.state === 'disconnected' ? '已断开连接' : '断开失败，会话未释放',
      },
    );
  }, [clearPresetState, perform, updateSession]);

  const selectCell = useCallback(
    (row: number, column: number): void => {
      if (sessionRef.current.state !== 'connected') return;
      const currentPreset = presetRef.current;
      if (!currentPreset?.blocks[row]?.[column]) return;
      const cell: Cell = { row, column };
      if (sameCell(selectedRef.current, cell) && !paramsError) return;
      selectedRef.current = cell;
      setSelectedState(cell);
      setParametersState(null);
      setParamsScene(null);
      setParamsError(null);
      setParamsLoading(true);
      void enqueue(async () => {
        if (!sameCell(selectedRef.current, cell)) return;
        const result = await fetchParamsDirect(cell);
        if (!result.ok && result.sessionError) {
          showToast('error', result.error ?? '读取模块参数失败');
        }
      });
    },
    [enqueue, fetchParamsDirect, paramsError, showToast],
  );

  const retryParams = useCallback((): void => {
    const cell = selectedRef.current;
    if (!cell || sessionRef.current.state !== 'connected') return;
    void enqueue(async () => {
      if (!sameCell(selectedRef.current, cell)) return;
      const result = await fetchParamsDirect(cell);
      if (!result.ok && result.sessionError) {
        showToast('error', result.error ?? '读取模块参数失败');
      }
    });
  }, [enqueue, fetchParamsDirect, showToast]);

  const refresh = useCallback(async (): Promise<TaskResult<PresetView>> => {
    if (sessionRef.current.state !== 'connected') return { ok: false, error: '当前未连接' };
    return perform(
      'refresh',
      async () => {
        const response = await api.getPreset();
        const cell = applyPreset(response.preset, selectedRef.current);
        if (cell) {
          const result = await fetchParamsDirect(cell);
          if (!result.ok) throw new Error(result.error ?? '读取模块参数失败');
        }
        return response.preset;
      },
      { success: () => '已刷新当前预设' },
    );
  }, [applyPreset, fetchParamsDirect, perform]);

  const switchScene = useCallback(
    async (scene: number): Promise<TaskResult<unknown>> => {
      const currentPreset = presetRef.current;
      if (sessionRef.current.state !== 'connected' || !currentPreset) {
        return { ok: false, error: '当前未连接' };
      }
      if (currentPreset.scene === scene) return { ok: true, data: null };
      // Target is the preset and scene the page showed before switching.
      const target = buildWriteTarget(currentPreset, selectedRef.current);
      return perform(
        'scene',
        async () => {
          const response = await api.setScene(scene, target);
          updateSession(response.session);
          const cell = applyPreset(response.preset, selectedRef.current);
          if (cell) {
            const result = await fetchParamsDirect(cell);
            if (!result.ok) throw new Error(result.error ?? '读取模块参数失败');
          }
          return response;
        },
        {
          success: (response) =>
            `已切换到场景 ${sceneLetter(response.preset.scene)} · ${sceneTitle(
              response.preset.scene_labels,
              response.preset.scene,
            )}`,
        },
      );
    },
    [applyPreset, fetchParamsDirect, perform, updateSession],
  );

  const toggleBypass = useCallback(
    async (row: number, column: number, bypassed: boolean): Promise<TaskResult<unknown>> => {
      const currentPreset = presetRef.current;
      const block = currentPreset?.blocks[row]?.[column];
      if (sessionRef.current.state !== 'connected' || !currentPreset || !block) {
        return { ok: false, error: '当前没有可操作的模块' };
      }
      const scene = currentPreset.scene;
      const target = targetForCell(currentPreset, { row, column });
      if (!target) return { ok: false, error: '当前没有可操作的模块' };
      return perform(
        'bypass',
        async () => {
          const response = await api.setBypass(row, column, bypassed, target);
          updateSession(response.session);
          applyPreset(response.preset, selectedRef.current);
          return response;
        },
        {
          success: () =>
            `场景 ${sceneLetter(scene)}：${block.model} ${bypassed ? '已旁路' : '已启用'}`,
        },
      );
    },
    [applyPreset, perform, updateSession],
  );

  const commitParameter = useCallback(
    async (
      cell: Cell,
      param: ParameterView,
      kind: ValueKind,
      value: number,
    ): Promise<CommitResult> => {
      const currentPreset = presetRef.current;
      const target = currentPreset ? targetForCell(currentPreset, cell) : null;
      if (!target) {
        return { ok: false, error: '目标模块已变化，请刷新后重试。' };
      }
      return enqueue(async () => {
        const key = `param:${param.id}`;
        setBusy(key);
        try {
          const response = await api.setParameter({
            row: cell.row,
            column: cell.column,
            param: param.id,
            value: { kind, value },
            target,
          });
          updateSession(response.session);
          if (sameCell(selectedRef.current, cell)) {
            setParametersState(response.parameters);
            setParamsError(null);
          }
          return { ok: true as const };
        } catch (error) {
          if (isTargetChanged(error)) {
            const message = await refreshAfterTargetChange(error.message);
            showToast('error', message);
            return { ok: false as const, error: message };
          }
          const message = errorMessage(error);
          await syncSession();
          return { ok: false as const, error: message };
        } finally {
          setBusy((current) => (current === key ? null : current));
        }
      });
    },
    [enqueue, refreshAfterTargetChange, showToast, syncSession, updateSession],
  );

  // Initial page load: read session only. Never auto-connect or auto-write.
  useEffect(() => {
    const controller = new AbortController();
    let cancelled = false;
    (async () => {
      try {
        const current = await api.getSession(controller.signal);
        if (cancelled) return;
        updateSession(current);
        if (current.state === 'connected') {
          void perform('refresh', async () => {
            const response = await api.getPreset();
            const cell = applyPreset(response.preset, null);
            if (cell) {
              const result = await fetchParamsDirect(cell);
              if (!result.ok) throw new Error(result.error ?? '读取模块参数失败');
            }
            return response.preset;
          });
        }
      } catch (error) {
        if (cancelled) return;
        if (error instanceof DOMException && error.name === 'AbortError') return;
        showToast('error', errorMessage(error));
      }
    })();
    return () => {
      cancelled = true;
      controller.abort();
    };
  }, [applyPreset, fetchParamsDirect, perform, showToast, updateSession]);

  // Poll through the same queue as edits so external changes become visible
  // without overlapping USB requests or interrupting an unfinished parameter edit.
  useEffect(() => {
    let cancelled = false;
    let timer: number;
    const poll = async () => {
      try {
        if (
          document.hidden || queuedTasksRef.current > 0 ||
          document.activeElement?.closest('.param-card')
        ) return;
        await enqueue(async () => {
          const current = await api.getSession();
          if (cancelled) return;
          updateSession(current);
          if (current.state !== 'connected') {
            clearPresetState();
            return;
          }
          const response = await api.getPreset();
          if (cancelled) return;
          const next = response.preset;
          const desired = selectedRef.current;
          const cell = desired && next.blocks[desired.row]?.[desired.column]
            ? desired : firstBlock(next);
          const params = cell ? await api.getBlockParams(cell.row, cell.column) : null;
          if (cancelled) return;
          // A physical scene/model change between the two reads is retried next tick.
          if (params && cell && (params.scene !== next.scene ||
              params.model_id !== next.blocks[cell.row][cell.column]?.model_id)) return;
          applyPreset(next, cell);
          setParametersState(params?.parameters ?? null);
          setParamsScene(params?.scene ?? null);
          setParamsError(null);
          setParamsLoading(false);
        });
      } catch (error) {
        if (!cancelled) {
          setParamsError(errorMessage(error));
          await syncSession();
        }
      } finally {
        if (!cancelled) timer = window.setTimeout(poll, 1000);
      }
    };
    timer = window.setTimeout(poll, 1000);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [applyPreset, clearPresetState, enqueue, syncSession, updateSession]);

  // The backend owns the device independently of browser tabs. Warn about
  // unsaved edits and reread state when a cached page returns.
  useEffect(() => {
    const onBeforeUnload = (event: BeforeUnloadEvent) => {
      if (sessionRef.current.dirty) {
        event.preventDefault();
        event.returnValue = '';
      }
    };
    const onPageShow = (event: PageTransitionEvent) => {
      if (event.persisted) window.location.reload();
    };
    window.addEventListener('beforeunload', onBeforeUnload);
    window.addEventListener('pageshow', onPageShow);
    return () => {
      window.removeEventListener('beforeunload', onBeforeUnload);
      window.removeEventListener('pageshow', onPageShow);
    };
  }, []);

  const busyParamId = useMemo(() => {
    if (busy && busy.startsWith('param:')) {
      const parsed = Number(busy.slice('param:'.length));
      return Number.isFinite(parsed) ? parsed : null;
    }
    return null;
  }, [busy]);

  const connected = session.state === 'connected';
  const interactive = connected && busy === null;

  return {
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
    connected,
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
  };
}

export type Controller = ReturnType<typeof useController>;
