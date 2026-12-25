import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { addEventListener, removeEventListener, toaster } from "@decky/api";
import { api } from "../api";
import {
  CalibrationReading,
  cloneProfile,
  EliteProfile,
  InputState,
  PluginStateSnapshot,
  USBDevicePresence,
  WaitingDefaultState,
} from "../types";

const EMPTY_INPUT: InputState = {
  buttons: [],
  leftTrigger: 0,
  rightTrigger: 0,
  leftStickX: 0,
  leftStickY: 0,
  rightStickX: 0,
  rightStickY: 0,
  rawLeftTrigger: 0,
  rawRightTrigger: 0,
  rawLeftStickX: 0,
  rawLeftStickY: 0,
  rawRightStickX: 0,
  rawRightStickY: 0,
  activeSlot: null,
  leftTriggerStop: null,
  rightTriggerStop: null,
  leftTriggerStopCode: null,
  rightTriggerStopCode: null,
};

const INITIAL_STATE: PluginStateSnapshot = {
  presence: {
    usbConnected: false,
    bluetoothConnected: false,
    serial: null,
    product: null,
    kernelDriver: null,
  },
  capturing: false,
  waitingDefault: { waiting: false },
  deviceInfo: null,
  battery: null,
  controllerName: "",
  activeSlot: null,
  slotsSerial: null,
  slots: {},
  blankSlots: [],
  calibrations: {},
  input: EMPTY_INPUT,
  library: { profiles: [], slotAssignments: {} },
  exportDir: "",
};

interface EliteContextValue {
  state: PluginStateSnapshot;
  busy: string | null;
  error: string | null;
  clearError: () => void;
  drafts: Record<number, EliteProfile>;
  dirtySlots: Record<number, boolean>;
  updateSlotDraft: (slot: number, profile: EliteProfile) => void;
  revertSlotDraft: (slot: number) => void;
  refreshState: () => Promise<void>;
  readController: () => Promise<boolean>;
  saveSlot: (slot: number, profile?: EliteProfile, libraryId?: string | null) => Promise<boolean>;
  cancelWaitDefault: () => Promise<void>;
  resetSlot: (slot: number, recommendedDeadZone?: boolean) => Promise<boolean>;
  resetAllSlots: (recommendedDeadZone?: boolean) => Promise<boolean>;
  writeName: (name: string) => Promise<boolean>;
  testRumble: (lg: number, rg: number, lt: number, rt: number, ms?: number) => Promise<void>;
  previewLight: (color: { red: number; green: number; blue: number } | null, brightness: number) => Promise<void>;
  startLiveCapture: () => Promise<boolean>;
  stopLiveCapture: () => Promise<void>;
  readCalibrations: () => Promise<void>;
  createLibraryProfile: (name: string) => Promise<EliteProfile | null>;
  saveLibraryProfile: (profile: EliteProfile) => Promise<EliteProfile | null>;
  duplicateLibraryProfile: (id: string, newName?: string) => Promise<EliteProfile | null>;
  renameLibraryProfile: (id: string, newName: string) => Promise<EliteProfile | null>;
  deleteLibraryProfile: (id: string) => Promise<boolean>;
  exportProfileFile: (profile: EliteProfile) => Promise<string | null>;
  importProfileFile: (path: string) => Promise<EliteProfile | null>;
}

const EliteContext = createContext<EliteContextValue | null>(null);

// Shared draft store across QAM and Full-Screen route instances in SharedJSContext.
let sharedSlots: Record<string, EliteProfile> = {};
let sharedDrafts: Record<number, EliteProfile> = {};
let sharedDirtySlots: Record<number, boolean> = {};
const draftSubscribers = new Set<() => void>();

function notifyDraftSubscribers() {
  draftSubscribers.forEach((fn) => fn());
}

function setSharedSlots(
  updater: (prev: Record<string, EliteProfile>) => Record<string, EliteProfile>
) {
  sharedSlots = updater(sharedSlots);
  notifyDraftSubscribers();
}

function setSharedDrafts(
  updater: (prev: Record<number, EliteProfile>) => Record<number, EliteProfile>,
  dirtyUpdater?: (prev: Record<number, boolean>) => Record<number, boolean>
) {
  sharedDrafts = updater(sharedDrafts);
  if (dirtyUpdater) sharedDirtySlots = dirtyUpdater(sharedDirtySlots);
  notifyDraftSubscribers();
}

export const EliteProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [state, setState] = useState<PluginStateSnapshot>(() => ({
    ...INITIAL_STATE,
    slots: { ...sharedSlots },
  }));
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [drafts, setDrafts] = useState<Record<number, EliteProfile>>(() => sharedDrafts);
  const [dirtySlots, setDirtySlots] = useState<Record<number, boolean>>(() => sharedDirtySlots);

  useEffect(() => {
    const sync = () => {
      setDrafts({ ...sharedDrafts });
      setDirtySlots({ ...sharedDirtySlots });
      setState((prev) => ({ ...prev, slots: { ...sharedSlots } }));
    };
    draftSubscribers.add(sync);
    return () => {
      draftSubscribers.delete(sync);
    };
  }, []);

  const toast = useCallback((title: string, body: string) => {
    try {
      toaster.toast({ title, body, duration: 3000 });
    } catch {
      // Ignore if toaster unavailable
    }
  }, []);

  const syncDraftsFromSlots = useCallback((slots: Record<string, EliteProfile>, force = false) => {
    setSharedDrafts(
      (prev) => {
        const next = { ...prev };
        for (const s of [1, 2, 3]) {
          const loaded = slots[String(s)];
          if (loaded && (force || !next[s])) {
            next[s] = cloneProfile(loaded);
          }
        }
        return next;
      },
      force ? () => ({}) : undefined
    );
  }, []);

  const refreshState = useCallback(async () => {
    const res = await api.getState();
    if (res.ok) {
      if (res.slots) {
        setSharedSlots(() => res.slots!);
        syncDraftsFromSlots(res.slots, false);
      }
      setState((prev) => ({
        ...prev,
        presence: res.presence ?? prev.presence,
        capturing: res.capturing ?? prev.capturing,
        waitingDefault: res.waitingDefault ?? prev.waitingDefault,
        deviceInfo: res.deviceInfo !== undefined ? res.deviceInfo : prev.deviceInfo,
        battery: res.battery !== undefined ? res.battery : prev.battery,
        controllerName: res.controllerName ?? prev.controllerName,
        activeSlot: res.activeSlot !== undefined ? res.activeSlot : prev.activeSlot,
        slotsSerial: res.slotsSerial !== undefined ? res.slotsSerial : prev.slotsSerial,
        slots: res.slots ?? prev.slots,
        blankSlots: res.blankSlots ?? prev.blankSlots,
        calibrations: res.calibrations ?? prev.calibrations,
        input: res.input ?? prev.input,
        library: res.library ?? prev.library,
        exportDir: res.exportDir ?? prev.exportDir,
      }));
    }
  }, [syncDraftsFromSlots]);

  useEffect(() => {
    refreshState();

    const onPresence = addEventListener<[USBDevicePresence]>("elite_presence", (presence) => {
      setState((prev) => ({ ...prev, presence }));
    });
    const onInput = addEventListener<[InputState]>("elite_input", (input) => {
      setState((prev) => ({
        ...prev,
        input,
        activeSlot: input.activeSlot !== null ? input.activeSlot : prev.activeSlot,
      }));
    });
    const onCapture = addEventListener<[{ capturing: boolean; reason?: string }]>(
      "elite_capture_changed",
      (payload) => {
        setState((prev) => ({ ...prev, capturing: payload.capturing }));
        if (!payload.capturing && payload.reason === "shortcut") {
          toast("EliteForge", "Controller released back to Steam (View + Menu)");
        } else if (!payload.capturing && payload.reason === "timeout") {
          toast("EliteForge", "Live capture timed out; controller returned to Steam");
        }
      }
    );
    const onWaiting = addEventListener<[WaitingDefaultState]>("elite_waiting_default", (waitingDefault) => {
      setState((prev) => ({ ...prev, waitingDefault }));
    });
    const onCalibration = addEventListener<[{ target: string; reading: CalibrationReading }]>(
      "elite_calibration_updated",
      (payload) => {
        setState((prev) => ({
          ...prev,
          calibrations: { ...prev.calibrations, [payload.target]: payload.reading },
        }));
      }
    );

    return () => {
      removeEventListener("elite_presence", onPresence);
      removeEventListener("elite_input", onInput);
      removeEventListener("elite_capture_changed", onCapture);
      removeEventListener("elite_waiting_default", onWaiting);
      removeEventListener("elite_calibration_updated", onCalibration);
    };
  }, [refreshState, toast]);

  const updateSlotDraft = useCallback((slot: number, profile: EliteProfile) => {
    setSharedDrafts(
      (prev) => ({ ...prev, [slot]: profile }),
      (prev) => ({ ...prev, [slot]: true })
    );
  }, []);

  const revertSlotDraft = useCallback((slot: number) => {
    const orig = sharedSlots[String(slot)];
    if (orig) {
      setSharedDrafts(
        (prev) => ({ ...prev, [slot]: cloneProfile(orig) }),
        (prev) => ({ ...prev, [slot]: false })
      );
    }
  }, []);

  const readController = useCallback(async () => {
    setError(null);
    setBusy("Reading controller profiles over USB…");
    try {
      const res = await api.readController();
      if (!res.ok) {
        setError(res.error ?? "Failed to read controller.");
        return false;
      }
      setState((prev) => ({
        ...prev,
        presence: res.presence ?? prev.presence,
        deviceInfo: res.deviceInfo ?? prev.deviceInfo,
        battery: res.battery ?? prev.battery,
        controllerName: res.controllerName ?? prev.controllerName,
        activeSlot: res.activeSlot !== undefined ? res.activeSlot : prev.activeSlot,
        slotsSerial: res.slotsSerial ?? prev.slotsSerial,
        slots: res.slots ?? prev.slots,
        blankSlots: res.blankSlots ?? prev.blankSlots,
      }));
      if (res.slots) {
        setSharedSlots(() => res.slots!);
        syncDraftsFromSlots(res.slots, true);
      }
      toast("EliteForge", "Loaded all 3 controller profiles");
      return true;
    } finally {
      setBusy(null);
    }
  }, [syncDraftsFromSlots, toast]);

  const saveSlot = useCallback(
    async (slot: number, profileOverride?: EliteProfile, libraryId: string | null = null) => {
      const targetProfile = profileOverride ?? drafts[slot];
      if (!targetProfile) return false;
      setError(null);
      setBusy(`Saving Profile ${slot} to controller…`);
      try {
        const res = await api.writeSlot(slot, targetProfile, libraryId);
        if (!res.ok) {
          setError(res.error ?? `Failed to save Profile ${slot}.`);
          return false;
        }
        if (res.profile) {
          setSharedSlots((prev) => ({ ...prev, [String(slot)]: res.profile! }));
          setState((prev) => ({
            ...prev,
            slots: { ...prev.slots, [String(slot)]: res.profile! },
            blankSlots: res.blankSlots ?? prev.blankSlots,
            library: res.library ?? prev.library,
          }));
          setSharedDrafts(
            (prev) => ({ ...prev, [slot]: cloneProfile(res.profile!) }),
            (prev) => ({ ...prev, [slot]: false })
          );
        }
        toast("EliteForge", `Saved & verified Profile ${slot} on controller`);
        return true;
      } finally {
        setBusy(null);
      }
    },
    [drafts, toast]
  );

  const cancelWaitDefault = useCallback(async () => {
    await api.cancelWaitDefault();
  }, []);

  const resetSlot = useCallback(
    async (slot: number, recommendedDeadZone = true) => {
      setError(null);
      setBusy(`Resetting Profile ${slot}…`);
      try {
        const res = await api.resetSlot(slot, recommendedDeadZone);
        if (!res.ok) {
          setError(res.error ?? `Failed to reset Profile ${slot}.`);
          return false;
        }
        if (res.profile) {
          setSharedSlots((prev) => ({ ...prev, [String(slot)]: res.profile! }));
          setState((prev) => ({
            ...prev,
            slots: { ...prev.slots, [String(slot)]: res.profile! },
            blankSlots: res.blankSlots ?? prev.blankSlots,
            library: res.library ?? prev.library,
          }));
          setSharedDrafts(
            (prev) => ({ ...prev, [slot]: cloneProfile(res.profile!) }),
            (prev) => ({ ...prev, [slot]: false })
          );
        }
        toast("EliteForge", `Reset Profile ${slot} to defaults`);
        return true;
      } finally {
        setBusy(null);
      }
    },
    [toast]
  );

  const resetAllSlots = useCallback(
    async (recommendedDeadZone = true) => {
      setError(null);
      setBusy("Resetting all 3 profiles…");
      try {
        const res = await api.resetAllSlots(recommendedDeadZone);
        if (!res.ok) {
          setError(res.error ?? "Failed to reset profiles.");
          return false;
        }
        if (res.slots) {
          setSharedSlots(() => res.slots!);
          setState((prev) => ({
            ...prev,
            slots: res.slots!,
            slotsSerial: res.slotsSerial !== undefined ? res.slotsSerial : prev.slotsSerial,
            blankSlots: res.blankSlots ?? [],
            library: res.library ?? prev.library,
          }));
          syncDraftsFromSlots(res.slots, true);
        }
        toast("EliteForge", "Reset all 3 profiles to defaults");
        return true;
      } finally {
        setBusy(null);
      }
    },
    [syncDraftsFromSlots, toast]
  );

  const writeName = useCallback(
    async (name: string) => {
      setError(null);
      setBusy("Saving controller name…");
      try {
        const res = await api.writeControllerName(name);
        if (!res.ok) {
          setError(res.error ?? "Failed to save controller name.");
          return false;
        }
        setState((prev) => ({ ...prev, controllerName: res.controllerName ?? name }));
        toast("EliteForge", `Controller renamed to "${res.controllerName ?? name}"`);
        return true;
      } finally {
        setBusy(null);
      }
    },
    [toast]
  );

  const testRumble = useCallback(async (lg: number, rg: number, lt: number, rt: number, ms = 450) => {
    setError(null);
    const res = await api.testRumble(lg, rg, lt, rt, ms);
    if (!res.ok) setError(res.error ?? "Vibration test failed.");
  }, []);

  const previewLight = useCallback(
    async (color: { red: number; green: number; blue: number } | null, brightness: number) => {
      setError(null);
      const res = await api.previewLight(color, brightness, 2200);
      if (!res.ok) setError(res.error ?? "LED preview failed.");
    },
    []
  );

  const startLiveCapture = useCallback(async () => {
    setError(null);
    setBusy("Starting live USB capture…");
    try {
      const res = await api.startLiveCapture();
      if (!res.ok) {
        setError(res.error ?? "Could not start live USB capture.");
        return false;
      }
      setState((prev) => ({ ...prev, capturing: true }));
      return true;
    } finally {
      setBusy(null);
    }
  }, []);

  const stopLiveCapture = useCallback(async () => {
    await api.stopLiveCapture();
    setState((prev) => ({ ...prev, capturing: false }));
  }, []);

  const readCalibrations = useCallback(async () => {
    setError(null);
    setBusy("Reading hardware calibrations…");
    try {
      const res = await api.readCalibrations();
      if (!res.ok) {
        setError(res.error ?? "Failed to read calibrations.");
        return;
      }
      if (res.calibrations) {
        setState((prev) => ({ ...prev, calibrations: res.calibrations! }));
      }
    } finally {
      setBusy(null);
    }
  }, []);

  const createLibraryProfile = useCallback(async (name: string) => {
    const res = await api.libraryCreate(name);
    if (!res.ok || !res.profile) {
      setError(res.error ?? "Failed to create profile.");
      return null;
    }
    if (res.library) setState((prev) => ({ ...prev, library: res.library! }));
    toast("EliteForge", `Created "${res.profile.name}"`);
    return res.profile;
  }, [toast]);

  const saveLibraryProfile = useCallback(async (profile: EliteProfile) => {
    const res = await api.librarySave(profile);
    if (!res.ok || !res.profile) {
      setError(res.error ?? "Failed to save library profile.");
      return null;
    }
    if (res.library) setState((prev) => ({ ...prev, library: res.library! }));
    toast("EliteForge", `Saved "${res.profile.name}" to library`);
    return res.profile;
  }, [toast]);

  const duplicateLibraryProfile = useCallback(async (id: string, newName?: string) => {
    const res = await api.libraryDuplicate(id, newName ?? null);
    if (!res.ok || !res.profile) {
      setError(res.error ?? "Failed to duplicate profile.");
      return null;
    }
    if (res.library) setState((prev) => ({ ...prev, library: res.library! }));
    toast("EliteForge", `Duplicated as "${res.profile.name}"`);
    return res.profile;
  }, [toast]);

  const renameLibraryProfile = useCallback(async (id: string, newName: string) => {
    const res = await api.libraryRename(id, newName);
    if (!res.ok || !res.profile) {
      setError(res.error ?? "Failed to rename profile.");
      return null;
    }
    if (res.library) setState((prev) => ({ ...prev, library: res.library! }));
    return res.profile;
  }, []);

  const deleteLibraryProfile = useCallback(async (id: string) => {
    const res = await api.libraryDelete(id);
    if (!res.ok) {
      setError(res.error ?? "Failed to delete profile.");
      return false;
    }
    if (res.library) setState((prev) => ({ ...prev, library: res.library! }));
    toast("EliteForge", "Deleted profile from library");
    return true;
  }, [toast]);

  const exportProfileFile = useCallback(async (profile: EliteProfile) => {
    const res = await api.libraryExportFile(profile);
    if (!res.ok || !res.path) {
      setError(res.error ?? "Failed to export profile.");
      return null;
    }
    toast("EliteForge", `Exported to ${res.path}`);
    return res.path;
  }, [toast]);

  const importProfileFile = useCallback(async (path: string) => {
    const res = await api.libraryImportFile(path);
    if (!res.ok || !res.profile) {
      setError(res.error ?? "Failed to import profile.");
      return null;
    }
    if (res.library) setState((prev) => ({ ...prev, library: res.library! }));
    toast("EliteForge", `Imported "${res.profile.name}"`);
    return res.profile;
  }, [toast]);

  return (
    <EliteContext.Provider
      value={{
        state,
        busy,
        error,
        clearError: () => setError(null),
        drafts,
        dirtySlots,
        updateSlotDraft,
        revertSlotDraft,
        refreshState,
        readController,
        saveSlot,
        cancelWaitDefault,
        resetSlot,
        resetAllSlots,
        writeName,
        testRumble,
        previewLight,
        startLiveCapture,
        stopLiveCapture,
        readCalibrations,
        createLibraryProfile,
        saveLibraryProfile,
        duplicateLibraryProfile,
        renameLibraryProfile,
        deleteLibraryProfile,
        exportProfileFile,
        importProfileFile,
      }}
    >
      {children}
    </EliteContext.Provider>
  );
};

export function useElite(): EliteContextValue {
  const ctx = useContext(EliteContext);
  if (!ctx) throw new Error("useElite must be used inside EliteProvider");
  return ctx;
}
