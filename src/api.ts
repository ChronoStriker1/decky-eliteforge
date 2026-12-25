import { callable } from "@decky/api";
import type {
  CalibrationReading,
  EliteProfile,
  PluginStateSnapshot,
  ProfileLibraryState,
  RGBColor,
  StickCheckState,
} from "./types";

export interface RpcBase {
  ok: boolean;
  error?: string;
  code?: string;
}

export const api = {
  getState: callable<[], RpcBase & Partial<PluginStateSnapshot>>("get_state"),
  readController: callable<[], RpcBase & Partial<PluginStateSnapshot>>("read_controller"),
  writeSlot: callable<
    [number, EliteProfile, string | null],
    RpcBase & { slot?: number; profile?: EliteProfile; blankSlots?: number[]; library?: ProfileLibraryState }
  >("write_slot"),
  cancelWaitDefault: callable<[], RpcBase>("cancel_wait_default"),
  resetSlot: callable<
    [number, boolean],
    RpcBase & { slot?: number; profile?: EliteProfile; blankSlots?: number[]; library?: ProfileLibraryState }
  >("reset_slot"),
  resetAllSlots: callable<
    [boolean],
    RpcBase & {
      slots?: Record<string, EliteProfile>;
      slotsSerial?: string | null;
      blankSlots?: number[];
      library?: ProfileLibraryState;
    }
  >("reset_all_slots"),
  writeControllerName: callable<[string], RpcBase & { controllerName?: string }>("write_controller_name"),
  testRumble: callable<[number, number, number, number, number], RpcBase>("test_rumble"),
  previewLight: callable<[RGBColor | null, number, number], RpcBase>("preview_light"),

  startLiveCapture: callable<[], RpcBase & { capturing?: boolean }>("start_live_capture"),
  stopLiveCapture: callable<[], RpcBase & { capturing?: boolean }>("stop_live_capture"),
  pingLiveCapture: callable<[], RpcBase & { capturing?: boolean }>("ping_live_capture"),

  stickCheckReset: callable<[], RpcBase & Partial<StickCheckState>>("stick_check_reset"),
  stickCheckSetPhase: callable<["idle" | "rest" | "motion"], RpcBase & Partial<StickCheckState>>("stick_check_set_phase"),
  stickCheckGet: callable<[], RpcBase & Partial<StickCheckState>>("stick_check_get"),

  readCalibrations: callable<[], RpcBase & { calibrations?: Record<string, CalibrationReading> }>("read_calibrations"),
  calibrationRead: callable<[string], RpcBase & { reading?: CalibrationReading }>("calibration_read"),
  calibrationStart: callable<[string], RpcBase & { target?: string }>("calibration_start"),
  calibrationPulse: callable<[number, number], RpcBase>("calibration_pulse"),

  libraryList: callable<[], RpcBase & { library?: ProfileLibraryState }>("library_list"),
  libraryCreate: callable<[string], RpcBase & { profile?: EliteProfile; library?: ProfileLibraryState }>("library_create"),
  librarySave: callable<[EliteProfile], RpcBase & { profile?: EliteProfile; library?: ProfileLibraryState }>("library_save"),
  libraryDuplicate: callable<[string, string | null], RpcBase & { profile?: EliteProfile; library?: ProfileLibraryState }>(
    "library_duplicate"
  ),
  libraryRename: callable<[string, string], RpcBase & { profile?: EliteProfile; library?: ProfileLibraryState }>(
    "library_rename"
  ),
  libraryDelete: callable<[string], RpcBase & { library?: ProfileLibraryState }>("library_delete"),
  libraryExportFile: callable<[EliteProfile], RpcBase & { path?: string }>("library_export_file"),
  listExportFiles: callable<
    [],
    RpcBase & { exportDir?: string; startDir?: string; files?: { name: string; path: string }[] }
  >("list_export_files"),
  libraryImportFile: callable<[string], RpcBase & { profile?: EliteProfile; library?: ProfileLibraryState }>(
    "library_import_file"
  ),
};
