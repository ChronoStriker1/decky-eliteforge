export type GamepadButtonKey =
  | "a"
  | "b"
  | "x"
  | "y"
  | "dpadUp"
  | "dpadDown"
  | "dpadLeft"
  | "dpadRight"
  | "leftBumper"
  | "rightBumper"
  | "leftStick"
  | "rightStick";

export type RemappableControlKey =
  | GamepadButtonKey
  | "leftTrigger"
  | "rightTrigger"
  | "paddleUpperRight"
  | "paddleLowerRight"
  | "paddleUpperLeft"
  | "paddleLowerLeft";

export type CurvePresetKey = "standard" | "aggressive" | "instant" | "delay" | "smooth";

export interface Assignment {
  kind: "standard" | "disabled" | "shift" | "button" | "key";
  button?: GamepadButtonKey;
  code?: number;
  usage?: number;
}

export interface RGBColor {
  red: number;
  green: number;
  blue: number;
}

export interface CurvePoint {
  x: number;
  y: number;
}

export interface StickCurve {
  points: [CurvePoint, CurvePoint, CurvePoint];
}

export interface StickSettings {
  curve: StickCurve;
  invertY: boolean;
  deadZone?: number;
  deadZonePercent?: number;
  preset?: CurvePresetKey | null;
}

export interface TriggerSettings {
  range: number;
  rangePercent?: number;
}

export interface VibrationSettings {
  leftGrip: number;
  rightGrip: number;
  leftTrigger: number;
  rightTrigger: number;
}

export interface LightSettings {
  brightness: number;
  color: RGBColor | null;
}

export interface SlotPages {
  normalMapping: number[];
  normalCurves: number[];
  shiftMapping: number[];
  shiftCurves: number[];
}

export interface EliteProfile {
  id: string;
  name: string;
  modified: string;
  buttons: Partial<Record<RemappableControlKey, Assignment>>;
  shiftButtons: Partial<Record<RemappableControlKey, Assignment>>;
  leftStick: StickSettings;
  rightStick: StickSettings;
  leftTrigger: TriggerSettings;
  rightTrigger: TriggerSettings;
  vibration: VibrationSettings;
  light: LightSettings;
  basePages: SlotPages;
  hasDefaultSettings?: boolean;
  shiftControl?: RemappableControlKey | null;
}

export interface USBDevicePresence {
  usbConnected: boolean;
  bluetoothConnected: boolean;
  serial: string | null;
  product: string | null;
  kernelDriver: string | null;
}

export interface DeviceInfo {
  deviceId: string;
  vendorId: number;
  productId: number;
  firmware: string;
  hardware: string;
}

export interface BatteryStatus {
  level: number;
  label: string;
}

export interface InputState {
  buttons: string[];
  leftTrigger: number;
  rightTrigger: number;
  leftStickX: number;
  leftStickY: number;
  rightStickX: number;
  rightStickY: number;
  rawLeftTrigger: number;
  rawRightTrigger: number;
  rawLeftStickX: number;
  rawLeftStickY: number;
  rawRightStickX: number;
  rawRightStickY: number;
  activeSlot: number | null;
  leftTriggerStop: string | null;
  rightTriggerStop: string | null;
  leftTriggerStopCode: number | null;
  rightTriggerStopCode: number | null;
}

export interface ProfileLibraryState {
  profiles: EliteProfile[];
  slotAssignments: Record<string, string>;
}

export interface WaitingDefaultState {
  waiting: boolean;
  activeSlot?: number | null;
  targetSlot?: number;
}

export interface CalibrationReading {
  target: "leftStick" | "rightStick" | "leftTrigger" | "rightTrigger";
  shortLabel: string;
  state: "idle" | "collecting" | "finished";
  collectingMask: number;
  isCollecting: boolean;
  values: number[];
}

export interface StickCheckData {
  reach: number[];
  restOffset: number;
  restSamples: number;
  restCentre: { x: number; y: number } | null;
  coverage: number;
  averageReach: number | null;
  minimumReach: number | null;
  shortDirections: string[];
  suggestedDeadZone: number | null;
}

export interface TriggerCheckData {
  rest: number;
  peak: number;
}

export interface StickCheckState {
  phase: "idle" | "rest" | "motion";
  leftStick: StickCheckData;
  rightStick: StickCheckData;
  leftTrigger: TriggerCheckData;
  rightTrigger: TriggerCheckData;
}

export interface PluginStateSnapshot {
  presence: USBDevicePresence;
  capturing: boolean;
  waitingDefault: WaitingDefaultState;
  deviceInfo: DeviceInfo | null;
  battery: BatteryStatus | null;
  controllerName: string;
  activeSlot: number | null;
  slotsSerial: string | null;
  slots: Record<string, EliteProfile>;
  blankSlots: number[];
  calibrations: Record<string, CalibrationReading>;
  input: InputState;
  library: ProfileLibraryState;
  exportDir: string;
}

// --- Static tables & helpers ---

export interface ControlMeta {
  key: RemappableControlKey;
  label: string;
  shortLabel: string;
  defaultOutputLabel: string;
  group: "paddles" | "face" | "shoulders" | "dpad" | "triggers";
}

export const ALL_CONTROLS: ControlMeta[] = [
  { key: "paddleUpperRight", label: "P1 (Upper Right Paddle)", shortLabel: "P1", defaultOutputLabel: "B", group: "paddles" },
  { key: "paddleLowerRight", label: "P2 (Lower Right Paddle)", shortLabel: "P2", defaultOutputLabel: "Y", group: "paddles" },
  { key: "paddleUpperLeft", label: "P3 (Upper Left Paddle)", shortLabel: "P3", defaultOutputLabel: "A", group: "paddles" },
  { key: "paddleLowerLeft", label: "P4 (Lower Left Paddle)", shortLabel: "P4", defaultOutputLabel: "X", group: "paddles" },
  { key: "a", label: "A Button", shortLabel: "A", defaultOutputLabel: "A", group: "face" },
  { key: "b", label: "B Button", shortLabel: "B", defaultOutputLabel: "B", group: "face" },
  { key: "x", label: "X Button", shortLabel: "X", defaultOutputLabel: "X", group: "face" },
  { key: "y", label: "Y Button", shortLabel: "Y", defaultOutputLabel: "Y", group: "face" },
  { key: "leftBumper", label: "Left Bumper (LB)", shortLabel: "LB", defaultOutputLabel: "LB", group: "shoulders" },
  { key: "rightBumper", label: "Right Bumper (RB)", shortLabel: "RB", defaultOutputLabel: "RB", group: "shoulders" },
  { key: "leftStick", label: "Left Stick Click (LS)", shortLabel: "LS", defaultOutputLabel: "LS", group: "shoulders" },
  { key: "rightStick", label: "Right Stick Click (RS)", shortLabel: "RS", defaultOutputLabel: "RS", group: "shoulders" },
  { key: "dpadUp", label: "D-Pad Up", shortLabel: "↑", defaultOutputLabel: "↑", group: "dpad" },
  { key: "dpadDown", label: "D-Pad Down", shortLabel: "↓", defaultOutputLabel: "↓", group: "dpad" },
  { key: "dpadLeft", label: "D-Pad Left", shortLabel: "←", defaultOutputLabel: "←", group: "dpad" },
  { key: "dpadRight", label: "D-Pad Right", shortLabel: "→", defaultOutputLabel: "→", group: "dpad" },
  { key: "leftTrigger", label: "Left Trigger (LT)", shortLabel: "LT", defaultOutputLabel: "LT", group: "triggers" },
  { key: "rightTrigger", label: "Right Trigger (RT)", shortLabel: "RT", defaultOutputLabel: "RT", group: "triggers" },
];

export const GAMEPAD_BUTTONS: { key: GamepadButtonKey; code: number; label: string; shortLabel: string }[] = [
  { key: "a", code: 0x04, label: "A", shortLabel: "A" },
  { key: "b", code: 0x05, label: "B", shortLabel: "B" },
  { key: "x", code: 0x06, label: "X", shortLabel: "X" },
  { key: "y", code: 0x07, label: "Y", shortLabel: "Y" },
  { key: "dpadUp", code: 0x08, label: "D-Pad Up", shortLabel: "↑" },
  { key: "dpadDown", code: 0x09, label: "D-Pad Down", shortLabel: "↓" },
  { key: "dpadLeft", code: 0x0a, label: "D-Pad Left", shortLabel: "←" },
  { key: "dpadRight", code: 0x0b, label: "D-Pad Right", shortLabel: "→" },
  { key: "leftBumper", code: 0x0c, label: "Left Bumper (LB)", shortLabel: "LB" },
  { key: "rightBumper", code: 0x0d, label: "Right Bumper (RB)", shortLabel: "RB" },
  { key: "leftStick", code: 0x0e, label: "Left Stick Click (LS)", shortLabel: "LS" },
  { key: "rightStick", code: 0x0f, label: "Right Stick Click (RS)", shortLabel: "RS" },
];

export const TRIGGER_KEYBOARD_KEYS: { usage: number; label: string }[] = [
  ..."ABCDEFGHIJKLMNOPQRSTUVWXYZ".split("").map((ch, i) => ({ usage: 0x04 + i, label: ch })),
  ..."1234567890".split("").map((ch, i) => ({ usage: 0x1e + i, label: ch })),
  { usage: 0x28, label: "Return" },
  { usage: 0x29, label: "Escape" },
  { usage: 0x2a, label: "Backspace" },
  { usage: 0x2b, label: "Tab" },
  { usage: 0x2c, label: "Space" },
  { usage: 0xe0, label: "Left Control" },
  { usage: 0xe1, label: "Left Shift" },
  { usage: 0xe2, label: "Left Alt" },
  ...Array.from({ length: 12 }, (_, i) => ({ usage: 0x3a + i, label: `F${i + 1}` })),
];

export const CURVE_PRESETS: Record<CurvePresetKey, { label: string; points: [CurvePoint, CurvePoint, CurvePoint] }> = {
  standard: { label: "Default (Linear)", points: [{ x: 0x2b, y: 0x2b }, { x: 0x7f, y: 0x7f }, { x: 0xbf, y: 0xbf }] },
  aggressive: { label: "Aggressive", points: [{ x: 0x2b, y: 0x50 }, { x: 0x7f, y: 0xa8 }, { x: 0xbf, y: 0xdc }] },
  instant: { label: "Instant", points: [{ x: 0x10, y: 0x60 }, { x: 0x40, y: 0xc0 }, { x: 0x80, y: 0xf0 }] },
  delay: { label: "Delay", points: [{ x: 0x2b, y: 0x10 }, { x: 0x7f, y: 0x50 }, { x: 0xbf, y: 0xa0 }] },
  smooth: { label: "Smooth", points: [{ x: 0x40, y: 0x20 }, { x: 0x7f, y: 0x7f }, { x: 0xbf, y: 0xdf }] },
};

export const COLOR_SWATCHES: { name: string; color: RGBColor }[] = [
  { name: "Xbox Green", color: { red: 0x10, green: 0xc8, blue: 0x10 } },
  { name: "Cyan", color: { red: 0x00, green: 0xd4, blue: 0xff } },
  { name: "Blue", color: { red: 0x1e, green: 0x66, blue: 0xff } },
  { name: "Purple", color: { red: 0x9b, green: 0x4d, blue: 0xff } },
  { name: "Magenta", color: { red: 0xff, green: 0x2e, blue: 0xa8 } },
  { name: "Red", color: { red: 0xff, green: 0x24, blue: 0x24 } },
  { name: "Orange", color: { red: 0xff, green: 0x6d, blue: 0x20 } },
  { name: "Gold", color: { red: 0xff, green: 0xd0, blue: 0x00 } },
  { name: "White", color: { red: 0xff, green: 0xff, blue: 0xff } },
];

export const MAX_DEAD_ZONE = 102;
export const RECOMMENDED_DEAD_ZONE = 28;

export function cloneProfile(p: EliteProfile): EliteProfile {
  return JSON.parse(JSON.stringify(p));
}

export function getAssignment(profile: EliteProfile, control: RemappableControlKey, shift: boolean): Assignment {
  const layer = shift ? profile.shiftButtons : profile.buttons;
  const asgn = layer[control];
  if (!asgn) return { kind: "standard" };
  if ((control === "leftTrigger" || control === "rightTrigger") && asgn.kind === "disabled") {
    return { kind: "standard" };
  }
  return asgn;
}

export function getShiftControl(profile: EliteProfile): RemappableControlKey | null {
  for (const c of ALL_CONTROLS) {
    if (profile.buttons[c.key]?.kind === "shift") return c.key;
  }
  return null;
}

export function setProfileAssignment(
  profile: EliteProfile,
  control: RemappableControlKey,
  assignment: Assignment,
  shift: boolean
): EliteProfile {
  const next = cloneProfile(profile);
  if (assignment.kind === "shift") {
    for (const c of ALL_CONTROLS) {
      if (c.key !== control) {
        if (next.buttons[c.key]?.kind === "shift") delete next.buttons[c.key];
        if (next.shiftButtons[c.key]?.kind === "shift") delete next.shiftButtons[c.key];
      }
    }
    next.buttons[control] = { kind: "shift" };
    next.shiftButtons[control] = { kind: "shift" };
    next.shiftControl = control;
    return next;
  }

  const layer = shift ? next.shiftButtons : next.buttons;
  const otherLayer = shift ? next.buttons : next.shiftButtons;
  const wasShift = layer[control]?.kind === "shift";

  if (assignment.kind === "standard") {
    delete layer[control];
  } else {
    layer[control] = assignment;
  }
  if (wasShift) {
    delete otherLayer[control];
  }
  next.shiftControl = getShiftControl(next);
  return next;
}

export function getStickDeadZone(stick: StickSettings): number {
  return stick.curve.points[0].y === 0 ? stick.curve.points[0].x : 0;
}

export function curvesEqual(a: StickCurve, b: StickCurve): boolean {
  return a.points.every((pt, i) => pt.x === b.points[i].x && pt.y === b.points[i].y);
}

export function curveWithDeadZone(curve: StickCurve, rawZone: number): StickCurve {
  const zone = Math.max(0, Math.min(Math.round(rawZone), MAX_DEAD_ZONE));
  const pts: [CurvePoint, CurvePoint, CurvePoint] = [
    { ...curve.points[0] },
    { ...curve.points[1] },
    { ...curve.points[2] },
  ];
  if (zone === 0) {
    if (pts[0].y !== 0) return { points: pts };
    pts[0] = { x: Math.max(1, Math.floor(pts[1].x / 2)), y: Math.max(1, Math.floor(pts[1].y / 2)) };
    return { points: pts };
  }
  const x0 = zone;
  let x1 = pts[1].x;
  let x2 = pts[2].x;
  if (x1 <= x0) x1 = Math.max(Math.floor((x0 + x2) / 2), x0 + 1);
  x1 = Math.min(x1, 253);
  x2 = Math.min(Math.max(x2, x1 + 1), 254);
  pts[0] = { x: zone, y: 0 };
  pts[1] = { x: x1, y: Math.max(pts[1].y, 1) };
  pts[2] = { x: x2, y: pts[2].y };
  return { points: pts };
}

export function getStickPreset(stick: StickSettings): CurvePresetKey | null {
  const zone = getStickDeadZone(stick);
  for (const key of Object.keys(CURVE_PRESETS) as CurvePresetKey[]) {
    const expected = curveWithDeadZone({ points: CURVE_PRESETS[key].points }, zone);
    if (curvesEqual(expected, stick.curve)) return key;
  }
  return null;
}

export function setStickDeadZone(stick: StickSettings, zone: number): StickSettings {
  const preset = getStickPreset(stick);
  const baseCurve: StickCurve = preset ? { points: CURVE_PRESETS[preset].points } : stick.curve;
  const nextCurve = curveWithDeadZone(baseCurve, zone);
  const nextZone = nextCurve.points[0].y === 0 ? nextCurve.points[0].x : 0;
  return {
    ...stick,
    curve: nextCurve,
    deadZone: nextZone,
    deadZonePercent: Math.floor((nextZone / 255) * 100 + 0.5),
    preset: preset,
  };
}

export function applyStickPreset(stick: StickSettings, preset: CurvePresetKey): StickSettings {
  const zone = getStickDeadZone(stick);
  const nextCurve = curveWithDeadZone({ points: CURVE_PRESETS[preset].points }, zone);
  return {
    ...stick,
    curve: nextCurve,
    deadZone: zone,
    deadZonePercent: Math.floor((zone / 255) * 100 + 0.5),
    preset,
  };
}

export function evaluateStickCurve(curve: StickCurve, input: number): number {
  const knots: [number, number][] = [
    [0, 0],
    ...curve.points.map((p): [number, number] => [p.x / 255, p.y / 255]),
    [1, 1],
  ];
  const x = Math.max(0, Math.min(1, input));
  for (let i = 1; i < knots.length; i++) {
    if (x <= knots[i][0]) {
      const [x0, y0] = knots[i - 1];
      const [x1, y1] = knots[i];
      if (x1 - x0 < 0.0001) return y1;
      return y0 + ((y1 - y0) * (x - x0)) / (x1 - x0);
    }
  }
  return 1;
}

export function rangeForPercent(percent: number): number {
  const clamped = Math.max(0, Math.min(100, percent));
  return Math.floor((clamped * 255) / 100 + 0.5);
}

export function rangePercent(range: number): number {
  return Math.floor((range / 255) * 100 + 0.5);
}

export function assignmentShortLabel(control: RemappableControlKey, asgn: Assignment): string {
  const meta = ALL_CONTROLS.find((c) => c.key === control);
  if (asgn.kind === "standard") return meta ? meta.defaultOutputLabel : "Default";
  if (asgn.kind === "disabled") return "Off";
  if (asgn.kind === "shift") return "Shift";
  if (asgn.kind === "button" && asgn.button) {
    return GAMEPAD_BUTTONS.find((b) => b.key === asgn.button)?.shortLabel ?? asgn.button;
  }
  if (asgn.kind === "key" && asgn.usage !== undefined) {
    return TRIGGER_KEYBOARD_KEYS.find((k) => k.usage === asgn.usage)?.label ?? `Key 0x${asgn.usage.toString(16)}`;
  }
  return "Default";
}

export function summarizePaddles(profile: EliteProfile): string {
  const paddles: RemappableControlKey[] = [
    "paddleUpperRight",
    "paddleLowerRight",
    "paddleUpperLeft",
    "paddleLowerLeft",
  ];
  return paddles
    .map((key, idx) => `P${idx + 1}:${assignmentShortLabel(key, getAssignment(profile, key, false))}`)
    .join("  ");
}

export function rgbToCss(color: RGBColor | null | undefined, brightness = 100): string {
  const f = Math.max(0.25, Math.min(1, brightness / 100));
  if (!color) {
    const v = Math.round(255 * f);
    return `rgb(${v}, ${v}, ${v})`;
  }
  return `rgb(${Math.round(color.red * f)}, ${Math.round(color.green * f)}, ${Math.round(color.blue * f)})`;
}
