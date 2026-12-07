import React, { useEffect, useState } from "react";
import { ButtonItem, DialogButton, Focusable, PanelSection, PanelSectionRow } from "@decky/ui";
import { api } from "../api";
import { useElite } from "../state/EliteContext";
import { cloneProfile, setStickDeadZone, StickCheckData, StickCheckState } from "../types";
import { ControllerSvg } from "./ControllerSvg";
import { WaitingDefaultBanner } from "./WaitingDefaultBanner";

const StickRadarSvg: React.FC<{ label: string; data: StickCheckData; size?: number }> = ({
  label,
  data,
  size = 144,
}) => {
  const cx = size / 2;
  const cy = size / 2;
  const r = size / 2 - 14;
  const sectors = data.reach.length || 72;

  const polygonPoints = data.reach
    .map((val, idx) => {
      const angle = ((idx + 0.5) / sectors) * Math.PI * 2;
      const rad = Math.min(1, val) * r;
      const x = cx + Math.cos(angle) * rad;
      const y = cy - Math.sin(angle) * rad;
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(" ");

  return (
    <div style={{ textAlign: "center" }}>
      <svg
        width={size}
        height={size}
        viewBox={`0 0 ${size} ${size}`}
        style={{ background: "rgba(15,18,24,0.85)", borderRadius: 10, border: "1px solid rgba(255,255,255,0.12)" }}
      >
        <circle cx={cx} cy={cy} r={r} fill="none" stroke="rgba(255,255,255,0.22)" strokeWidth={1.2} />
        <circle cx={cx} cy={cy} r={r * 0.95} fill="none" stroke="rgba(46,230,82,0.25)" strokeDasharray="3 3" strokeWidth={1} />
        <circle cx={cx} cy={cy} r={r * 0.5} fill="none" stroke="rgba(255,255,255,0.1)" strokeWidth={1} />
        <line x1={cx - r} y1={cy} x2={cx + r} y2={cy} stroke="rgba(255,255,255,0.1)" />
        <line x1={cx} y1={cy - r} x2={cx} y2={cy + r} stroke="rgba(255,255,255,0.1)" />
        {data.coverage > 0 && (
          <polygon points={polygonPoints} fill="rgba(46,230,82,0.25)" stroke="#2ee652" strokeWidth={1.8} />
        )}
        {data.restCentre && (
          <circle
            cx={cx + data.restCentre.x * r}
            cy={cy - data.restCentre.y * r}
            r={3.5}
            fill="#ffa834"
            stroke="#fff"
            strokeWidth={1}
          />
        )}
      </svg>
      <div style={{ fontSize: 12, fontWeight: 700, marginTop: 4 }}>{label}</div>
      <div style={{ fontSize: 11, color: "#9aa5b4" }}>
        Drift: {(data.restOffset * 100).toFixed(1)}% · Coverage: {Math.round(data.coverage * 100)}%
      </div>
      {data.suggestedDeadZone !== null && (
        <div style={{ fontSize: 11, color: "#ffd27a" }}>Suggested DZ: {data.suggestedDeadZone}%</div>
      )}
      {data.shortDirections.length > 0 && (
        <div style={{ fontSize: 11, color: "#ff9090" }}>Short: {data.shortDirections.join(", ")}</div>
      )}
    </div>
  );
};

export const LiveTestAndTools: React.FC = () => {
  const { state, busy, drafts, updateSlotDraft, startLiveCapture, stopLiveCapture } = useElite();
  const [checkState, setCheckState] = useState<StickCheckState | null>(null);

  // Keep live capture alive while this screen is mounted, and ALWAYS release on unmount!
  useEffect(() => {
    if (!state.capturing) return;
    const pingTimer = window.setInterval(() => {
      api.pingLiveCapture();
    }, 10000);
    return () => {
      window.clearInterval(pingTimer);
    };
  }, [state.capturing]);

  useEffect(() => {
    return () => {
      api.stopLiveCapture();
    };
  }, []);

  // Poll stick check state while a check phase is running
  useEffect(() => {
    if (!state.capturing || !checkState || checkState.phase === "idle") return;
    const timer = window.setInterval(async () => {
      const res = await api.stickCheckGet();
      if (res.ok && res.leftStick && res.rightStick && res.leftTrigger && res.rightTrigger && res.phase) {
        setCheckState({
          phase: res.phase,
          leftStick: res.leftStick,
          rightStick: res.rightStick,
          leftTrigger: res.leftTrigger,
          rightTrigger: res.rightTrigger,
        });
      }
    }, 250);
    return () => window.clearInterval(timer);
  }, [state.capturing, checkState?.phase]);

  const setPhase = async (phase: "idle" | "rest" | "motion") => {
    if (phase !== "idle" && !state.capturing) {
      const ok = await startLiveCapture();
      if (!ok) return;
    }
    const res = await api.stickCheckSetPhase(phase);
    if (res.ok && res.leftStick && res.rightStick && res.leftTrigger && res.rightTrigger && res.phase) {
      setCheckState({
        phase: res.phase,
        leftStick: res.leftStick,
        rightStick: res.rightStick,
        leftTrigger: res.leftTrigger,
        rightTrigger: res.rightTrigger,
      });
    }
  };

  const resetCheck = async () => {
    const res = await api.stickCheckReset();
    if (res.ok && res.leftStick && res.rightStick && res.leftTrigger && res.rightTrigger && res.phase) {
      setCheckState({
        phase: res.phase,
        leftStick: res.leftStick,
        rightStick: res.rightStick,
        leftTrigger: res.leftTrigger,
        rightTrigger: res.rightTrigger,
      });
    }
  };

  const applySuggestedDeadZonesToSlot = (slot: number) => {
    const base = drafts[slot] ?? state.slots[String(slot)];
    if (!base || !checkState) return;
    const next = cloneProfile(base);
    if (checkState.leftStick.suggestedDeadZone !== null) {
      const byteVal = Math.round((checkState.leftStick.suggestedDeadZone / 100) * 255);
      next.leftStick = setStickDeadZone(next.leftStick, byteVal);
    }
    if (checkState.rightStick.suggestedDeadZone !== null) {
      const byteVal = Math.round((checkState.rightStick.suggestedDeadZone / 100) * 255);
      next.rightStick = setStickDeadZone(next.rightStick, byteVal);
    }
    updateSlotDraft(slot, next);
  };

  const inp = state.input;

  return (
    <div style={{ paddingBottom: 32 }}>
      <WaitingDefaultBanner />

      <PanelSection title="Live Input & Paddle Tester">
        <PanelSectionRow>
          <div style={{ fontSize: 12, color: "#b8c2d0", lineHeight: 1.5, marginBottom: 6 }}>
            Live Capture temporarily detaches the Linux <code>xpad</code> driver so EliteForge can stream raw
            0x20/0x0C paddle, stick, trigger, and hair-trigger-lock telemetry directly over USB.
            <br />
            <strong style={{ color: "#ffd27a" }}>
              Shortcut: Hold View + Menu for 1.5s at any time to immediately return the controller to Steam.
            </strong>
          </div>
        </PanelSectionRow>

        <PanelSectionRow>
          {!state.capturing ? (
            <ButtonItem
              layout="below"
              disabled={Boolean(busy) || !state.presence.usbConnected}
              onClick={startLiveCapture}
            >
              Start Live Capture
            </ButtonItem>
          ) : (
            <ButtonItem layout="below" onClick={stopLiveCapture}>
              Release Controller Back to Steam
            </ButtonItem>
          )}
        </PanelSectionRow>

        <PanelSectionRow>
          <div style={{ padding: "8px 0" }}>
            <ControllerSvg input={inp} activeSlot={state.activeSlot} maxWidth={380} />
          </div>
        </PanelSectionRow>

        <PanelSectionRow>
          <div
            style={{
              display: "grid",
              gridTemplateColumns: "1fr 1fr",
              gap: 10,
              fontSize: 12,
              background: "rgba(255,255,255,0.04)",
              padding: 10,
              borderRadius: 8,
            }}
          >
            <div>
              <div style={{ color: "#8f99a8" }}>Active Hardware Slot</div>
              <div style={{ fontWeight: 700 }}>
                {inp.activeSlot === null
                  ? "—"
                  : inp.activeSlot === 0
                  ? "Profile 0 (Default)"
                  : `Profile ${inp.activeSlot}`}
              </div>
            </div>
            <div>
              <div style={{ color: "#8f99a8" }}>Hair Trigger Locks</div>
              <div style={{ fontWeight: 700 }}>
                LT: {inp.leftTriggerStop ?? "—"} · RT: {inp.rightTriggerStop ?? "—"}
              </div>
            </div>
            <div>
              <div style={{ color: "#8f99a8" }}>Left Stick (Processed / Raw)</div>
              <div style={{ fontFamily: "monospace" }}>
                ({inp.leftStickX}, {inp.leftStickY}) / ({inp.rawLeftStickX}, {inp.rawLeftStickY})
              </div>
            </div>
            <div>
              <div style={{ color: "#8f99a8" }}>Right Stick (Processed / Raw)</div>
              <div style={{ fontFamily: "monospace" }}>
                ({inp.rightStickX}, {inp.rightStickY}) / ({inp.rawRightStickX}, {inp.rawRightStickY})
              </div>
            </div>
            <div>
              <div style={{ color: "#8f99a8" }}>Triggers (Processed / Raw)</div>
              <div style={{ fontFamily: "monospace" }}>
                LT {inp.leftTrigger}/{inp.rawLeftTrigger} · RT {inp.rightTrigger}/{inp.rawRightTrigger}
              </div>
            </div>
            <div>
              <div style={{ color: "#8f99a8" }}>Pressed Controls</div>
              <div style={{ fontWeight: 600, color: "#2ee652" }}>
                {inp.buttons.length ? inp.buttons.join(", ") : "None"}
              </div>
            </div>
          </div>
        </PanelSectionRow>
      </PanelSection>

      <PanelSection title="Stick & Trigger Health Check">
        <PanelSectionRow>
          <div style={{ fontSize: 12, color: "#b8c2d0", lineHeight: 1.45 }}>
            Measures raw 0x0C rest drift and 360° edge circularity across 72 sectors, then suggests a dead zone if
            your sticks rest off centre.
          </div>
        </PanelSectionRow>

        <PanelSectionRow>
          <Focusable flow-children="horizontal" style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
            <DialogButton
              disabled={!state.presence.usbConnected}
              onClick={() => setPhase("rest")}
              style={{
                width: "auto",
                padding: "7px 12px",
                background: checkState?.phase === "rest" ? "#d98218" : undefined,
              }}
            >
              1. Measure Rest (Hands Off)
            </DialogButton>
            <DialogButton
              disabled={!state.presence.usbConnected}
              onClick={() => setPhase("motion")}
              style={{
                width: "auto",
                padding: "7px 12px",
                background: checkState?.phase === "motion" ? "#1b8a3a" : undefined,
              }}
            >
              2. Circle Sticks & Pull Triggers
            </DialogButton>
            <DialogButton onClick={() => setPhase("idle")} style={{ width: "auto", padding: "7px 12px" }}>
              Stop
            </DialogButton>
            <DialogButton onClick={resetCheck} style={{ width: "auto", padding: "7px 12px" }}>
              Reset
            </DialogButton>
          </Focusable>
        </PanelSectionRow>

        {checkState && (
          <>
            <PanelSectionRow>
              <div style={{ display: "flex", justifyContent: "space-around", gap: 16, padding: "8px 0" }}>
                <StickRadarSvg label="Left Stick" data={checkState.leftStick} />
                <StickRadarSvg label="Right Stick" data={checkState.rightStick} />
              </div>
            </PanelSectionRow>
            <PanelSectionRow>
              <div style={{ fontSize: 12, color: "#b8c2d0" }}>
                Triggers — LT rest {checkState.leftTrigger.rest} / peak {checkState.leftTrigger.peak} · RT rest{" "}
                {checkState.rightTrigger.rest} / peak {checkState.rightTrigger.peak} (max 1023)
              </div>
            </PanelSectionRow>
            {(checkState.leftStick.suggestedDeadZone !== null ||
              checkState.rightStick.suggestedDeadZone !== null) && (
              <PanelSectionRow>
                <Focusable flow-children="horizontal" style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                  {[1, 2, 3].map((slot) => (
                    <DialogButton
                      key={slot}
                      disabled={!drafts[slot] && !state.slots[String(slot)]}
                      onClick={() => applySuggestedDeadZonesToSlot(slot)}
                      style={{ width: "auto", padding: "6px 12px", fontSize: 12 }}
                    >
                      Apply Suggested Dead Zones to Slot {slot} Draft
                    </DialogButton>
                  ))}
                </Focusable>
              </PanelSectionRow>
            )}
          </>
        )}
      </PanelSection>
    </div>
  );
};
