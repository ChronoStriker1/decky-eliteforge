import React, { useState } from "react";
import {
  ButtonItem,
  DropdownItem,
  DropdownOption,
  Navigation,
  PanelSection,
  PanelSectionRow,
} from "@decky/ui";
import { useElite } from "../state/EliteContext";
import {
  ALL_CONTROLS,
  Assignment,
  GAMEPAD_BUTTONS,
  GamepadButtonKey,
  getAssignment,
  RemappableControlKey,
  rgbToCss,
  setProfileAssignment,
  summarizePaddles,
} from "../types";
import { WaitingDefaultBanner } from "./WaitingDefaultBanner";

const PADDLE_KEYS: RemappableControlKey[] = [
  "paddleUpperRight",
  "paddleLowerRight",
  "paddleUpperLeft",
  "paddleLowerLeft",
];

function encodeOpt(a: Assignment): string {
  if (a.kind === "button" && a.button) return `btn:${a.button}`;
  return a.kind;
}

function decodeOpt(val: string): Assignment {
  if (val === "standard") return { kind: "standard" };
  if (val === "disabled") return { kind: "disabled" };
  if (val === "shift") return { kind: "shift" };
  if (val.startsWith("btn:")) {
    const key = val.slice(4) as GamepadButtonKey;
    const found = GAMEPAD_BUTTONS.find((b) => b.key === key);
    return { kind: "button", button: key, code: found?.code };
  }
  return { kind: "standard" };
}

export const QuickAccessPanel: React.FC = () => {
  const { state, busy, drafts, dirtySlots, updateSlotDraft, readController, saveSlot } = useElite();
  const [selectedSlot, setSelectedSlot] = useState<number>(1);

  const openFullEditor = (subRoute = "/eliteforge/slot-1") => {
    Navigation.CloseSideMenus();
    Navigation.Navigate(subRoute);
  };

  const activeDraft = drafts[selectedSlot] ?? state.slots[String(selectedSlot)];
  const hasLoadedSlots = Boolean(state.slots["1"] || state.slots["2"] || state.slots["3"]);

  return (
    <div>
      <WaitingDefaultBanner />

      <PanelSection title="Controller Status">
        <PanelSectionRow>
          <div style={{ fontSize: 12, lineHeight: 1.5 }}>
            <div style={{ display: "flex", alignItems: "center", gap: 8, fontWeight: 700 }}>
              <span
                style={{
                  width: 9,
                  height: 9,
                  borderRadius: "50%",
                  background: state.presence.usbConnected
                    ? "#2ee652"
                    : state.presence.bluetoothConnected
                    ? "#ffa834"
                    : "#ff5c5c",
                  display: "inline-block",
                }}
              />
              {state.presence.usbConnected
                ? state.controllerName || "Xbox Elite Series 2 (USB)"
                : state.presence.bluetoothConnected
                ? "Bluetooth Only (Plug in USB)"
                : "No Elite Series 2 on USB"}
            </div>
            {state.presence.usbConnected && (
              <div style={{ color: "#9aa5b4", fontSize: 11, marginTop: 2 }}>
                {state.deviceInfo ? `FW ${state.deviceInfo.firmware}` : "Ready to read"}
                {state.activeSlot !== null
                  ? ` · Active: ${state.activeSlot === 0 ? "Default" : `Slot ${state.activeSlot}`}`
                  : ""}
                {state.battery ? ` · Battery: ${state.battery.label}` : ""}
              </div>
            )}
            {!state.presence.usbConnected && state.presence.bluetoothConnected && (
              <div style={{ color: "#ffd27a", fontSize: 11, marginTop: 4 }}>
                Hardware profiles can only be read/written over USB (same as Windows/macOS).
              </div>
            )}
          </div>
        </PanelSectionRow>

        <PanelSectionRow>
          <ButtonItem
            layout="below"
            disabled={Boolean(busy) || !state.presence.usbConnected}
            onClick={readController}
          >
            {hasLoadedSlots ? "Re-Read Controller Profiles" : "Read Controller Profiles"}
          </ButtonItem>
        </PanelSectionRow>

        <PanelSectionRow>
          <ButtonItem layout="below" onClick={() => openFullEditor(`/eliteforge/slot-${selectedSlot}`)}>
            Open Full-Screen Editor
          </ButtonItem>
        </PanelSectionRow>
      </PanelSection>

      {hasLoadedSlots && (
        <PanelSection title="Quick Paddle Editor">
          <PanelSectionRow>
            <DropdownItem
              label="Editing Slot"
              rgOptions={[1, 2, 3].map((slot) => {
                const p = drafts[slot] ?? state.slots[String(slot)];
                return {
                  data: slot,
                  label: `Profile ${slot}${dirtySlots[slot] ? " *" : ""}${p ? ` (${summarizePaddles(p)})` : ""}`,
                };
              })}
              selectedOption={selectedSlot}
              onChange={(opt) => setSelectedSlot(Number(opt.data))}
            />
          </PanelSectionRow>

          {activeDraft &&
            PADDLE_KEYS.map((key) => {
              const meta = ALL_CONTROLS.find((c) => c.key === key)!;
              const current = getAssignment(activeDraft, key, false);
              const options: DropdownOption[] = [
                { data: "standard", label: `Default (${meta.defaultOutputLabel})` },
                { data: "disabled", label: "Unmapped (Off)" },
                { data: "shift", label: "Shift Modifier" },
                ...GAMEPAD_BUTTONS.map((b) => ({ data: `btn:${b.key}`, label: b.label })),
              ];
              return (
                <PanelSectionRow key={`${selectedSlot}-${key}`}>
                  <DropdownItem
                    label={`${meta.shortLabel} (${meta.label.split("(")[1]?.replace(")", "") ?? ""})`}
                    rgOptions={options}
                    selectedOption={encodeOpt(current)}
                    onChange={(opt) => {
                      updateSlotDraft(
                        selectedSlot,
                        setProfileAssignment(activeDraft, key, decodeOpt(String(opt.data)), false)
                      );
                    }}
                  />
                </PanelSectionRow>
              );
            })}

          {activeDraft && (
            <PanelSectionRow>
              <ButtonItem
                layout="below"
                disabled={Boolean(busy) || !state.presence.usbConnected}
                onClick={() => saveSlot(selectedSlot, activeDraft, null)}
              >
                Save Profile {selectedSlot} to Controller{dirtySlots[selectedSlot] ? " *" : ""}
              </ButtonItem>
            </PanelSectionRow>
          )}
        </PanelSection>
      )}

      {state.library.profiles.length > 0 && (
        <PanelSection title="Quick Apply from Library">
          {state.library.profiles.slice(0, 4).map((prof) => (
            <PanelSectionRow key={prof.id}>
              <ButtonItem
                layout="below"
                label={
                  <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
                    <span
                      style={{
                        width: 8,
                        height: 8,
                        borderRadius: "50%",
                        background: rgbToCss(prof.light.color, prof.light.brightness),
                        display: "inline-block",
                      }}
                    />
                    {prof.name}
                  </span>
                }
                description={summarizePaddles(prof)}
                disabled={Boolean(busy) || !state.presence.usbConnected}
                onClick={() => saveSlot(selectedSlot, prof, prof.id)}
              >
                Write to Slot {selectedSlot}
              </ButtonItem>
            </PanelSectionRow>
          ))}
        </PanelSection>
      )}

      <PanelSection title="Tools">
        <PanelSectionRow>
          <ButtonItem layout="below" onClick={() => openFullEditor("/eliteforge/live-test")}>
            Live Paddle Test & Stick Check
          </ButtonItem>
        </PanelSectionRow>
        <PanelSectionRow>
          <ButtonItem layout="below" onClick={() => openFullEditor("/eliteforge/controller")}>
            Calibration & Controller Settings
          </ButtonItem>
        </PanelSectionRow>
      </PanelSection>
    </div>
  );
};
