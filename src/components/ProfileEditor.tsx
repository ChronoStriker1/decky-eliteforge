import React, { useMemo, useState } from "react";
import {
  ButtonItem,
  DialogButton,
  DropdownItem,
  DropdownOption,
  Focusable,
  PanelSection,
  PanelSectionRow,
  SliderField,
  TextField,
  ToggleField,
} from "@decky/ui";
import { useElite } from "../state/EliteContext";
import {
  ALL_CONTROLS,
  applyStickPreset,
  Assignment,
  assignmentShortLabel,
  cloneProfile,
  COLOR_SWATCHES,
  ControlMeta,
  CURVE_PRESETS,
  CurvePresetKey,
  EliteProfile,
  GAMEPAD_BUTTONS,
  GamepadButtonKey,
  getAssignment,
  getShiftControl,
  getStickDeadZone,
  getStickPreset,
  MAX_DEAD_ZONE,
  rangeForPercent,
  rangePercent,
  RECOMMENDED_DEAD_ZONE,
  RemappableControlKey,
  rgbToCss,
  setProfileAssignment,
  setStickDeadZone,
  StickSettings,
  TRIGGER_KEYBOARD_KEYS,
} from "../types";
import { ControllerSvg } from "./ControllerSvg";
import { CurveGraphSvg } from "./CurveGraphSvg";
import { WaitingDefaultBanner } from "./WaitingDefaultBanner";

type EditorTab = "buttons" | "sticks" | "triggers" | "light" | "actions";

interface ProfileEditorProps {
  profile: EliteProfile;
  mode: "slot" | "library";
  slotNumber?: number;
  dirty?: boolean;
  onChange: (updated: EliteProfile) => void;
  onSaveSlot?: () => Promise<boolean>;
  onRevertSlot?: () => void;
  onSaveLibrary?: () => Promise<void>;
  onWriteLibraryToSlot?: (slot: number) => Promise<void>;
  onDeleteLibrary?: () => Promise<void>;
  onDuplicateLibrary?: () => Promise<void>;
}

function encodeAssignmentOption(a: Assignment): string {
  if (a.kind === "button" && a.button) return `btn:${a.button}`;
  if (a.kind === "key" && a.usage !== undefined) return `key:${a.usage}`;
  return a.kind;
}

function decodeAssignmentOption(val: string): Assignment {
  if (val === "standard") return { kind: "standard" };
  if (val === "disabled") return { kind: "disabled" };
  if (val === "shift") return { kind: "shift" };
  if (val.startsWith("btn:")) {
    const key = val.slice(4) as GamepadButtonKey;
    const found = GAMEPAD_BUTTONS.find((b) => b.key === key);
    return { kind: "button", button: key, code: found?.code };
  }
  if (val.startsWith("key:")) {
    return { kind: "key", usage: parseInt(val.slice(4), 10) };
  }
  return { kind: "standard" };
}

function buildOptionsForControl(ctrl: ControlMeta): DropdownOption[] {
  const opts: DropdownOption[] = [
    { data: "standard", label: `Default (${ctrl.defaultOutputLabel})` },
  ];
  if (ctrl.group !== "triggers") {
    opts.push({ data: "disabled", label: "Unmapped (Off)" });
  }
  opts.push({ data: "shift", label: "Shift Modifier" });
  if (ctrl.group === "triggers") {
    for (const k of TRIGGER_KEYBOARD_KEYS) {
      opts.push({ data: `key:${k.usage}`, label: `Key: ${k.label}` });
    }
  } else {
    for (const b of GAMEPAD_BUTTONS) {
      opts.push({ data: `btn:${b.key}`, label: b.label });
    }
  }
  return opts;
}

export const ProfileEditor: React.FC<ProfileEditorProps> = ({
  profile,
  mode,
  slotNumber,
  dirty = false,
  onChange,
  onSaveSlot,
  onRevertSlot,
  onSaveLibrary,
  onWriteLibraryToSlot,
  onDeleteLibrary,
  onDuplicateLibrary,
}) => {
  const {
    state,
    busy,
    resetSlot,
    testRumble,
    previewLight,
    saveLibraryProfile,
    exportProfileFile,
    saveSlot,
  } = useElite();

  const [tab, setTab] = useState<EditorTab>("buttons");
  const [shiftLayer, setShiftLayer] = useState(false);
  const [highlighted, setHighlighted] = useState<RemappableControlKey | null>("paddleUpperRight");
  const [showAdvancedCurves, setShowAdvancedCurves] = useState(false);

  const shiftControl = useMemo(() => getShiftControl(profile), [profile]);

  const paddleLabels = useMemo(
    () => ({
      p1: assignmentShortLabel("paddleUpperRight", getAssignment(profile, "paddleUpperRight", shiftLayer)),
      p2: assignmentShortLabel("paddleLowerRight", getAssignment(profile, "paddleLowerRight", shiftLayer)),
      p3: assignmentShortLabel("paddleUpperLeft", getAssignment(profile, "paddleUpperLeft", shiftLayer)),
      p4: assignmentShortLabel("paddleLowerLeft", getAssignment(profile, "paddleLowerLeft", shiftLayer)),
    }),
    [profile, shiftLayer]
  );

  const setControl = (control: RemappableControlKey, asgn: Assignment) => {
    setHighlighted(control);
    onChange(setProfileAssignment(profile, control, asgn, shiftLayer));
  };

  const updateStick = (side: "leftStick" | "rightStick", nextStick: StickSettings) => {
    const next = cloneProfile(profile);
    next[side] = nextStick;
    onChange(next);
  };

  const renderControlGroup = (title: string, group: ControlMeta["group"]) => {
    const controls = ALL_CONTROLS.filter((c) => c.group === group);
    return (
      <PanelSection title={title}>
        {controls.map((ctrl) => {
          const current = getAssignment(profile, ctrl.key, shiftLayer);
          const options = buildOptionsForControl(ctrl);
          return (
            <PanelSectionRow key={`${ctrl.key}-${shiftLayer}`}>
              <DropdownItem
                label={ctrl.label}
                rgOptions={options}
                selectedOption={encodeAssignmentOption(current)}
                onChange={(opt) => setControl(ctrl.key, decodeAssignmentOption(String(opt.data)))}
                onMenuWillOpen={() => setHighlighted(ctrl.key)}
              />
            </PanelSectionRow>
          );
        })}
      </PanelSection>
    );
  };

  const renderStickEditor = (label: string, side: "leftStick" | "rightStick") => {
    const stick = profile[side];
    const dz = getStickDeadZone(stick);
    const dzPct = Math.floor((dz / 255) * 100 + 0.5);
    const preset = getStickPreset(stick);
    const presetOptions: DropdownOption[] = [
      ...(Object.keys(CURVE_PRESETS) as CurvePresetKey[]).map((k) => ({
        data: k,
        label: CURVE_PRESETS[k].label,
      })),
      ...(preset === null ? [{ data: "custom", label: "Custom" }] : []),
    ];

    return (
      <PanelSection title={label}>
        <PanelSectionRow>
          <div style={{ display: "flex", gap: 16, alignItems: "center", padding: "6px 0" }}>
            <CurveGraphSvg stick={stick} size={148} />
            <div style={{ flex: 1, fontSize: 12, color: "#b8c2d0", lineHeight: 1.5 }}>
              <div>
                <strong>Preset:</strong> {preset ? CURVE_PRESETS[preset].label : "Custom"}
              </div>
              <div>
                <strong>Dead Zone:</strong> {dzPct}% ({dz}/255)
              </div>
              <div>
                <strong>Invert Y:</strong> {stick.invertY ? "Yes" : "No"}
              </div>
              <div style={{ marginTop: 6, color: "#8f99a8", fontSize: 11 }}>
                Points: {stick.curve.points.map((p) => `(${p.x},${p.y})`).join(" ")}
              </div>
            </div>
          </div>
        </PanelSectionRow>

        <PanelSectionRow>
          <DropdownItem
            label="Response Curve"
            rgOptions={presetOptions}
            selectedOption={preset ?? "custom"}
            onChange={(opt) => {
              const key = String(opt.data);
              if (key !== "custom") {
                updateStick(side, applyStickPreset(stick, key as CurvePresetKey));
              }
            }}
          />
        </PanelSectionRow>

        <PanelSectionRow>
          <SliderField
            label={`Inner Dead Zone (${dzPct}%)`}
            description="Elite Series 2 sticks often rest 5–10% off centre; 11% is recommended."
            value={dz}
            min={0}
            max={MAX_DEAD_ZONE}
            step={1}
            showValue={false}
            onChange={(val) => updateStick(side, setStickDeadZone(stick, val))}
          />
        </PanelSectionRow>

        <PanelSectionRow>
          <ButtonItem
            layout="below"
            onClick={() => updateStick(side, setStickDeadZone(stick, RECOMMENDED_DEAD_ZONE))}
          >
            Set Recommended 11% Dead Zone
          </ButtonItem>
        </PanelSectionRow>

        <PanelSectionRow>
          <ToggleField
            label="Invert Y-Axis"
            checked={stick.invertY}
            onChange={(checked) => updateStick(side, { ...stick, invertY: checked })}
          />
        </PanelSectionRow>

        {showAdvancedCurves &&
          stick.curve.points.map((pt, idx) => (
            <React.Fragment key={idx}>
              <PanelSectionRow>
                <SliderField
                  label={`Point ${idx + 1} Input X (${pt.x})`}
                  value={pt.x}
                  min={0}
                  max={255}
                  step={1}
                  onChange={(val) => {
                    const pts = stick.curve.points.map((p) => ({ ...p })) as typeof stick.curve.points;
                    pts[idx].x = Math.round(val);
                    updateStick(side, { ...stick, curve: { points: pts } });
                  }}
                />
              </PanelSectionRow>
              <PanelSectionRow>
                <SliderField
                  label={`Point ${idx + 1} Output Y (${pt.y})`}
                  value={pt.y}
                  min={0}
                  max={255}
                  step={1}
                  onChange={(val) => {
                    const pts = stick.curve.points.map((p) => ({ ...p })) as typeof stick.curve.points;
                    pts[idx].y = Math.round(val);
                    updateStick(side, { ...stick, curve: { points: pts } });
                  }}
                />
              </PanelSectionRow>
            </React.Fragment>
          ))}
      </PanelSection>
    );
  };

  const tabs: { key: EditorTab; label: string }[] = [
    { key: "buttons", label: "Paddles & Buttons" },
    { key: "sticks", label: "Sticks" },
    { key: "triggers", label: "Triggers & Rumble" },
    { key: "light", label: "Light" },
    { key: "actions", label: "Save / Library" },
  ];

  const isBlankSlot = mode === "slot" && slotNumber !== undefined && state.blankSlots.includes(slotNumber);

  return (
    <div style={{ paddingBottom: 32 }}>
      <WaitingDefaultBanner />

      {/* Header bar */}
      <div
        style={{
          display: "flex",
          flexWrap: "wrap",
          justifyContent: "space-between",
          alignItems: "center",
          gap: 10,
          marginBottom: 12,
          padding: "10px 14px",
          background: "rgba(255,255,255,0.05)",
          borderRadius: 8,
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
          <div
            style={{
              width: 14,
              height: 14,
              borderRadius: "50%",
              background: rgbToCss(profile.light.color, profile.light.brightness),
              boxShadow: `0 0 8px ${rgbToCss(profile.light.color, profile.light.brightness)}`,
            }}
          />
          <div>
            <div style={{ fontWeight: 700, fontSize: 16 }}>
              {mode === "slot" ? `Controller Slot ${slotNumber}` : profile.name}
              {dirty ? " • Unsaved" : ""}
              {isBlankSlot ? " (Factory Blank)" : ""}
            </div>
            <div style={{ fontSize: 12, color: "#9aa5b4" }}>
              Paddles: P1 {paddleLabels.p1} · P2 {paddleLabels.p2} · P3 {paddleLabels.p3} · P4 {paddleLabels.p4}
            </div>
          </div>
        </div>

        <Focusable style={{ display: "flex", gap: 8 }}>
          {mode === "slot" && onSaveSlot && (
            <DialogButton
              disabled={Boolean(busy) || !state.presence.usbConnected}
              onClick={onSaveSlot}
              style={{
                width: "auto",
                padding: "8px 16px",
                background: dirty ? "#1b8a3a" : undefined,
                fontWeight: 700,
              }}
            >
              Save to Controller
            </DialogButton>
          )}
          {mode === "library" && onSaveLibrary && (
            <DialogButton
              disabled={Boolean(busy)}
              onClick={onSaveLibrary}
              style={{ width: "auto", padding: "8px 16px", background: "#1b8a3a", fontWeight: 700 }}
            >
              Save to Library
            </DialogButton>
          )}
        </Focusable>
      </div>

      {/* Sub-tab strip */}
      <Focusable
        flow-children="horizontal"
        style={{ display: "flex", flexWrap: "wrap", gap: 6, marginBottom: 14 }}
      >
        {tabs.map((t) => (
          <DialogButton
            key={t.key}
            onClick={() => setTab(t.key)}
            style={{
              width: "auto",
              padding: "6px 12px",
              fontSize: 13,
              background: tab === t.key ? "#2f6fed" : "rgba(255,255,255,0.08)",
              fontWeight: tab === t.key ? 700 : 500,
            }}
          >
            {t.label}
          </DialogButton>
        ))}
      </Focusable>

      {tab === "buttons" && (
        <>
          <div style={{ marginBottom: 12 }}>
            <ControllerSvg
              highlighted={highlighted}
              lightColor={profile.light.color}
              brightness={profile.light.brightness}
              activeSlot={mode === "slot" ? slotNumber ?? null : null}
              paddleLabels={paddleLabels}
              maxWidth={340}
            />
          </div>

          <PanelSection title="Mapping Layer">
            <PanelSectionRow>
              <ToggleField
                label={shiftLayer ? "Editing Shift Layer (Held)" : "Editing Normal Layer"}
                description={
                  shiftControl
                    ? `Shift button is ${ALL_CONTROLS.find((c) => c.key === shiftControl)?.label ?? shiftControl}`
                    : "Assign any control to 'Shift Modifier' to enable a second layer of mappings."
                }
                checked={shiftLayer}
                onChange={setShiftLayer}
              />
            </PanelSectionRow>
          </PanelSection>

          {renderControlGroup("Back Paddles (P1–P4)", "paddles")}
          {renderControlGroup("Face Buttons (A / B / X / Y)", "face")}
          {renderControlGroup("Bumpers & Stick Clicks", "shoulders")}
          {renderControlGroup("D-Pad", "dpad")}
          {renderControlGroup("Triggers (Keyboard Key on Xbox/Windows)", "triggers")}
        </>
      )}

      {tab === "sticks" && (
        <>
          <PanelSection>
            <PanelSectionRow>
              <ToggleField
                label="Show Fine-Tune Curve Point Sliders"
                description="Manually edit the 3 (X, Y) hardware curve control points (0–255)."
                checked={showAdvancedCurves}
                onChange={setShowAdvancedCurves}
              />
            </PanelSectionRow>
          </PanelSection>
          {renderStickEditor("Left Stick", "leftStick")}
          {renderStickEditor("Right Stick", "rightStick")}
        </>
      )}

      {tab === "triggers" && (
        <>
          <PanelSection title="Trigger Activation Range">
            <PanelSectionRow>
              <SliderField
                label={`Left Trigger Full Press at ${rangePercent(profile.leftTrigger.range)}%`}
                description="Lower values reach 100% pull sooner. 0% makes the trigger instant on/off."
                value={rangePercent(profile.leftTrigger.range)}
                min={0}
                max={100}
                step={1}
                showValue={false}
                onChange={(pct) => {
                  const next = cloneProfile(profile);
                  next.leftTrigger = { range: rangeForPercent(pct), rangePercent: pct };
                  onChange(next);
                }}
              />
            </PanelSectionRow>
            <PanelSectionRow>
              <SliderField
                label={`Right Trigger Full Press at ${rangePercent(profile.rightTrigger.range)}%`}
                description="Lower values reach 100% pull sooner. 0% makes the trigger instant on/off."
                value={rangePercent(profile.rightTrigger.range)}
                min={0}
                max={100}
                step={1}
                showValue={false}
                onChange={(pct) => {
                  const next = cloneProfile(profile);
                  next.rightTrigger = { range: rangeForPercent(pct), rangePercent: pct };
                  onChange(next);
                }}
              />
            </PanelSectionRow>
          </PanelSection>

          <PanelSection title="Vibration Strength (0–100%)">
            {(
              [
                ["leftGrip", "Left Grip Motor (Strong)"],
                ["rightGrip", "Right Grip Motor (Weak)"],
                ["leftTrigger", "Left Trigger Motor"],
                ["rightTrigger", "Right Trigger Motor"],
              ] as const
            ).map(([field, lbl]) => (
              <PanelSectionRow key={field}>
                <SliderField
                  label={`${lbl} (${profile.vibration[field]}%)`}
                  value={profile.vibration[field]}
                  min={0}
                  max={100}
                  step={5}
                  showValue={false}
                  onChange={(val) => {
                    const next = cloneProfile(profile);
                    next.vibration[field] = Math.round(val);
                    onChange(next);
                  }}
                />
              </PanelSectionRow>
            ))}
            <PanelSectionRow>
              <ButtonItem
                layout="below"
                disabled={Boolean(busy) || !state.presence.usbConnected}
                onClick={() =>
                  testRumble(
                    profile.vibration.leftGrip,
                    profile.vibration.rightGrip,
                    profile.vibration.leftTrigger,
                    profile.vibration.rightTrigger,
                    500
                  )
                }
              >
                Test Vibration on Controller
              </ButtonItem>
            </PanelSectionRow>
          </PanelSection>
        </>
      )}

      {tab === "light" && (
        <PanelSection title="Xbox Button Light">
          <PanelSectionRow>
            <div style={{ display: "flex", alignItems: "center", gap: 14, padding: "6px 0" }}>
              <div
                style={{
                  width: 44,
                  height: 44,
                  borderRadius: "50%",
                  background: "#101216",
                  border: `3px solid ${rgbToCss(profile.light.color, profile.light.brightness)}`,
                  boxShadow: `0 0 18px ${rgbToCss(profile.light.color, profile.light.brightness)}`,
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "center",
                  fontWeight: 800,
                  fontSize: 20,
                  color: rgbToCss(profile.light.color, profile.light.brightness),
                }}
              >
                X
              </div>
              <div style={{ fontSize: 13 }}>
                <div style={{ fontWeight: 600 }}>
                  {profile.light.color
                    ? `Custom RGB (${profile.light.color.red}, ${profile.light.color.green}, ${profile.light.color.blue})`
                    : "Default White"}
                </div>
                <div style={{ color: "#9aa5b4", fontSize: 12 }}>Brightness: {profile.light.brightness}%</div>
              </div>
            </div>
          </PanelSectionRow>

          <PanelSectionRow>
            <SliderField
              label={`Brightness (${profile.light.brightness}%)`}
              value={profile.light.brightness}
              min={0}
              max={100}
              step={5}
              showValue={false}
              onChange={(val) => {
                const next = cloneProfile(profile);
                next.light.brightness = Math.round(val);
                onChange(next);
              }}
            />
          </PanelSectionRow>

          <PanelSectionRow>
            <ToggleField
              label="Use Custom Color"
              description="Off keeps the factory white Xbox button light."
              checked={profile.light.color !== null}
              onChange={(enabled) => {
                const next = cloneProfile(profile);
                next.light.color = enabled ? { red: 0x10, green: 0xc8, blue: 0x10 } : null;
                onChange(next);
              }}
            />
          </PanelSectionRow>

          {profile.light.color && (
            <>
              <PanelSectionRow>
                <Focusable
                  flow-children="horizontal"
                  style={{ display: "flex", flexWrap: "wrap", gap: 8, padding: "4px 0" }}
                >
                  {COLOR_SWATCHES.map((sw) => (
                    <DialogButton
                      key={sw.name}
                      onClick={() => {
                        const next = cloneProfile(profile);
                        next.light.color = { ...sw.color };
                        onChange(next);
                      }}
                      style={{
                        width: "auto",
                        minWidth: 0,
                        padding: "6px 10px",
                        display: "flex",
                        alignItems: "center",
                        gap: 6,
                        fontSize: 12,
                      }}
                    >
                      <span
                        style={{
                          width: 12,
                          height: 12,
                          borderRadius: "50%",
                          background: rgbToCss(sw.color, 100),
                          display: "inline-block",
                        }}
                      />
                      {sw.name}
                    </DialogButton>
                  ))}
                </Focusable>
              </PanelSectionRow>

              {(
                [
                  ["red", "Red"],
                  ["green", "Green"],
                  ["blue", "Blue"],
                ] as const
              ).map(([ch, lbl]) => (
                <PanelSectionRow key={ch}>
                  <SliderField
                    label={`${lbl} (${profile.light.color![ch]})`}
                    value={profile.light.color![ch]}
                    min={0}
                    max={255}
                    step={1}
                    showValue={false}
                    onChange={(val) => {
                      const next = cloneProfile(profile);
                      if (!next.light.color) next.light.color = { red: 255, green: 255, blue: 255 };
                      next.light.color[ch] = Math.round(val);
                      onChange(next);
                    }}
                  />
                </PanelSectionRow>
              ))}
            </>
          )}

          <PanelSectionRow>
            <ButtonItem
              layout="below"
              disabled={Boolean(busy) || !state.presence.usbConnected}
              onClick={() => previewLight(profile.light.color, profile.light.brightness)}
            >
              Preview Color on Controller (2s)
            </ButtonItem>
          </PanelSectionRow>
        </PanelSection>
      )}

      {tab === "actions" && (
        <>
          {mode === "library" && (
            <PanelSection title="Profile Name">
              <PanelSectionRow>
                <TextField
                  label="Name"
                  value={profile.name}
                  onChange={(e) => {
                    const next = cloneProfile(profile);
                    next.name = e.target.value;
                    onChange(next);
                  }}
                />
              </PanelSectionRow>
            </PanelSection>
          )}

          {mode === "slot" && slotNumber !== undefined && (
            <PanelSection title={`Controller Slot ${slotNumber} Actions`}>
              <PanelSectionRow>
                <ButtonItem
                  layout="below"
                  disabled={Boolean(busy) || !state.presence.usbConnected}
                  onClick={() => onSaveSlot?.()}
                >
                  Save to Controller Slot {slotNumber}
                </ButtonItem>
              </PanelSectionRow>

              {dirty && onRevertSlot && (
                <PanelSectionRow>
                  <ButtonItem layout="below" onClick={onRevertSlot}>
                    Revert Unsaved Changes
                  </ButtonItem>
                </PanelSectionRow>
              )}

              {state.library.profiles.length > 0 && (
                <PanelSectionRow>
                  <DropdownItem
                    label="Load from Library into Draft"
                    rgOptions={[
                      { data: "", label: "Choose a saved profile…" },
                      ...state.library.profiles.map((p) => ({ data: p.id, label: p.name })),
                    ]}
                    selectedOption=""
                    onChange={(opt) => {
                      const id = String(opt.data);
                      const found = state.library.profiles.find((p) => p.id === id);
                      if (found) {
                        const loaded = cloneProfile(found);
                        loaded.basePages = profile.basePages;
                        onChange(loaded);
                      }
                    }}
                  />
                </PanelSectionRow>
              )}

              <PanelSectionRow>
                <ButtonItem
                  layout="below"
                  onClick={async () => {
                    const copy = cloneProfile(profile);
                    copy.id = `${Date.now()}-${Math.random().toString(16).slice(2)}`;
                    copy.name = `Slot ${slotNumber} Backup`;
                    await saveLibraryProfile(copy);
                  }}
                >
                  Save Copy to Profile Library
                </ButtonItem>
              </PanelSectionRow>

              <PanelSectionRow>
                <ButtonItem layout="below" onClick={() => exportProfileFile(profile)}>
                  Export as .elitesetup File
                </ButtonItem>
              </PanelSectionRow>

              <PanelSectionRow>
                <ButtonItem
                  layout="below"
                  disabled={Boolean(busy) || !state.presence.usbConnected}
                  onClick={() => resetSlot(slotNumber, true)}
                >
                  Reset Slot {slotNumber} to Default (11% Dead Zone)
                </ButtonItem>
              </PanelSectionRow>

              <PanelSectionRow>
                <ButtonItem
                  layout="below"
                  disabled={Boolean(busy) || !state.presence.usbConnected}
                  onClick={() => resetSlot(slotNumber, false)}
                >
                  Reset Slot {slotNumber} to Pure Factory (0% Dead Zone)
                </ButtonItem>
              </PanelSectionRow>
            </PanelSection>
          )}

          {mode === "library" && (
            <PanelSection title="Library Profile Actions">
              <PanelSectionRow>
                <ButtonItem layout="below" onClick={() => onSaveLibrary?.()}>
                  Save Changes to Library
                </ButtonItem>
              </PanelSectionRow>

              {[1, 2, 3].map((slot) => (
                <PanelSectionRow key={slot}>
                  <ButtonItem
                    layout="below"
                    disabled={Boolean(busy) || !state.presence.usbConnected}
                    onClick={() =>
                      onWriteLibraryToSlot
                        ? onWriteLibraryToSlot(slot)
                        : saveSlot(slot, profile, profile.id)
                    }
                  >
                    Write to Controller Slot {slot}
                  </ButtonItem>
                </PanelSectionRow>
              ))}

              <PanelSectionRow>
                <ButtonItem layout="below" onClick={() => onDuplicateLibrary?.()}>
                  Duplicate Profile
                </ButtonItem>
              </PanelSectionRow>

              <PanelSectionRow>
                <ButtonItem layout="below" onClick={() => exportProfileFile(profile)}>
                  Export as .elitesetup File
                </ButtonItem>
              </PanelSectionRow>

              <PanelSectionRow>
                <ButtonItem layout="below" onClick={() => onDeleteLibrary?.()}>
                  Delete from Library
                </ButtonItem>
              </PanelSectionRow>
            </PanelSection>
          )}
        </>
      )}
    </div>
  );
};
