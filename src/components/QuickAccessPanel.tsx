import React, { useState } from "react";
import {
  ButtonItem,
  DropdownItem,
  Navigation,
  PanelSection,
  PanelSectionRow,
} from "@decky/ui";
import { useElite } from "../state/EliteContext";
import {
  ALL_CONTROLS,
  getAssignment,
  rgbToCss,
  setProfileAssignment,
  summarizePaddles,
} from "../types";
import { ColorDot } from "./ColorDot";
import {
  buildOptionsForControl,
  decodeAssignmentOption,
  encodeAssignmentOption,
} from "./ProfileEditor";
import { WaitingDefaultBanner } from "./WaitingDefaultBanner";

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
              <ColorDot
                size={9}
                color={
                  state.presence.usbConnected
                    ? "#2ee652"
                    : state.presence.bluetoothConnected
                    ? "#ffa834"
                    : "#ff5c5c"
                }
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
            ALL_CONTROLS.filter((c) => c.group === "paddles").map((meta) => {
              const current = getAssignment(activeDraft, meta.key, false);
              return (
                <PanelSectionRow key={`${selectedSlot}-${meta.key}`}>
                  <DropdownItem
                    label={meta.label}
                    rgOptions={buildOptionsForControl(meta)}
                    selectedOption={encodeAssignmentOption(current)}
                    onChange={(opt) => {
                      updateSlotDraft(
                        selectedSlot,
                        setProfileAssignment(activeDraft, meta.key, decodeAssignmentOption(String(opt.data)), false)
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
                    <ColorDot size={8} color={rgbToCss(prof.light.color, prof.light.brightness)} />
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
