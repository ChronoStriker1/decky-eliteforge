import React from "react";
import { ButtonItem, PanelSection, PanelSectionRow, SidebarNavigation } from "@decky/ui";
import { FaGamepad, FaFolderOpen, FaWrench } from "react-icons/fa";
import { useElite } from "../state/EliteContext";
import { rgbToCss } from "../types";
import { CalibrationAndController } from "./CalibrationAndController";
import { ColorDot } from "./ColorDot";
import { LibraryPage } from "./LibraryPage";
import { LiveTestAndTools } from "./LiveTestAndTools";
import { ProfileEditor } from "./ProfileEditor";
import { WaitingDefaultBanner } from "./WaitingDefaultBanner";

const SlotPage: React.FC<{ slot: number }> = ({ slot }) => {
  const { state, busy, drafts, dirtySlots, updateSlotDraft, revertSlotDraft, readController, saveSlot } = useElite();
  const draft = drafts[slot] ?? state.slots[String(slot)];

  if (!draft) {
    return (
      <div>
        <WaitingDefaultBanner />
        <PanelSection title={`Controller Profile ${slot}`}>
          <PanelSectionRow>
            <div style={{ fontSize: 13, color: "#b8c2d0", lineHeight: 1.5 }}>
              {state.presence.usbConnected
                ? "Your Elite Series 2 is plugged in over USB. Click below to read all 3 hardware profiles from the controller."
                : state.presence.bluetoothConnected
                ? "An Elite Series 2 is connected over Bluetooth. Connect it with a USB cable to read and edit hardware profiles (same requirement as Windows and macOS)."
                : "Connect your Xbox Elite Series 2 controller via USB to read and edit hardware profiles."}
            </div>
          </PanelSectionRow>
          <PanelSectionRow>
            <ButtonItem
              layout="below"
              disabled={Boolean(busy) || !state.presence.usbConnected}
              onClick={readController}
            >
              Read Profiles from Controller
            </ButtonItem>
          </PanelSectionRow>
        </PanelSection>
      </div>
    );
  }

  return (
    <ProfileEditor
      profile={draft}
      mode="slot"
      slotNumber={slot}
      dirty={Boolean(dirtySlots[slot])}
      onChange={(next) => updateSlotDraft(slot, next)}
      onSaveSlot={() => saveSlot(slot, draft, null)}
      onRevertSlot={() => revertSlotDraft(slot)}
    />
  );
};

export const FullPage: React.FC = () => {
  const { state, drafts, dirtySlots } = useElite();

  const slotIcon = (slot: number) => {
    const prof = drafts[slot] ?? state.slots[String(slot)];
    const color = prof ? rgbToCss(prof.light.color, prof.light.brightness) : "#8a94a6";
    return <ColorDot size={12} color={color} glow={prof ? 6 : undefined} />;
  };

  return (
    <SidebarNavigation
      title="EliteForge"
      showTitle
      pages={[
        ...[1, 2, 3].map((slot) => ({
          title: `Profile ${slot}${dirtySlots[slot] ? " *" : ""}`,
          content: <SlotPage slot={slot} />,
          route: `/eliteforge/slot-${slot}`,
          icon: slotIcon(slot),
          hideTitle: true,
        })),
        "separator",
        {
          title: `Library (${state.library.profiles.length})`,
          content: <LibraryPage />,
          route: "/eliteforge/library",
          icon: <FaFolderOpen />,
          hideTitle: true,
        },
        {
          title: "Live Test & Stick Check",
          content: <LiveTestAndTools />,
          route: "/eliteforge/live-test",
          icon: <FaGamepad />,
          hideTitle: true,
        },
        {
          title: "Calibration & Controller",
          content: <CalibrationAndController />,
          route: "/eliteforge/controller",
          icon: <FaWrench />,
          hideTitle: true,
        },
      ]}
    />
  );
};
