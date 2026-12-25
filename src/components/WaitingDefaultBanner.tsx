import React from "react";
import { DialogButton, Focusable } from "@decky/ui";
import { api } from "../api";
import { useElite } from "../state/EliteContext";

export const WaitingDefaultBanner: React.FC = () => {
  const { state, busy, error, clearError } = useElite();

  return (
    <>
      {state.waitingDefault.waiting && (
        <div
          style={{
            background: "rgba(255, 165, 0, 0.16)",
            border: "1px solid rgba(255, 180, 40, 0.7)",
            borderRadius: 8,
            padding: "10px 12px",
            marginBottom: 10,
          }}
        >
          <div style={{ fontWeight: 700, color: "#ffd27a", marginBottom: 4 }}>
            Switch Controller to Profile 0 (Default)
          </div>
          <div style={{ fontSize: 12, color: "#f1f4f8", lineHeight: 1.4, marginBottom: 8 }}>
            The Elite Series 2 only accepts writes when no profile light is lit
            {state.waitingDefault.activeSlot ? ` (currently on Profile ${state.waitingDefault.activeSlot})` : ""}.
            Press the physical Profile button on the controller — saving will continue automatically.
          </div>
          <Focusable>
            <DialogButton onClick={() => api.cancelWaitDefault()} style={{ width: "auto", padding: "6px 14px" }}>
              Cancel Save
            </DialogButton>
          </Focusable>
        </div>
      )}

      {busy && !state.waitingDefault.waiting && (
        <div
          style={{
            background: "rgba(59, 158, 255, 0.14)",
            border: "1px solid rgba(59, 158, 255, 0.45)",
            borderRadius: 8,
            padding: "8px 12px",
            marginBottom: 10,
            fontSize: 13,
            color: "#cce6ff",
          }}
        >
          {busy}
        </div>
      )}

      {error && (
        <div
          style={{
            background: "rgba(255, 72, 72, 0.16)",
            border: "1px solid rgba(255, 92, 92, 0.65)",
            borderRadius: 8,
            padding: "10px 12px",
            marginBottom: 10,
          }}
        >
          <div style={{ fontSize: 12, color: "#ffc2c2", marginBottom: 6 }}>{error}</div>
          <Focusable>
            <DialogButton onClick={clearError} style={{ width: "auto", padding: "4px 12px", fontSize: 12 }}>
              Dismiss
            </DialogButton>
          </Focusable>
        </div>
      )}
    </>
  );
};
