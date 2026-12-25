import React, { useEffect, useRef, useState } from "react";
import { ButtonItem, DialogButton, Focusable, PanelSection, PanelSectionRow, TextField } from "@decky/ui";
import { api } from "../api";
import { useElite } from "../state/EliteContext";
import { CalibrationReading } from "../types";
import { WaitingDefaultBanner } from "./WaitingDefaultBanner";

type CalTarget = "leftStick" | "rightStick" | "leftTrigger" | "rightTrigger";

const TARGETS: { key: CalTarget; label: string; isTrigger: boolean }[] = [
  { key: "leftStick", label: "Left Stick (LS)", isTrigger: false },
  { key: "rightStick", label: "Right Stick (RS)", isTrigger: false },
  { key: "leftTrigger", label: "Left Trigger (LT)", isTrigger: true },
  { key: "rightTrigger", label: "Right Trigger (RT)", isTrigger: true },
];

type WizardStage =
  | { kind: "idle" }
  | { kind: "starting" }
  | { kind: "clockwise" }
  | { kind: "counterClockwise" }
  | { kind: "push"; index: number }
  | { kind: "setLock"; index: number }
  | { kind: "pulls"; index: number }
  | { kind: "letGo"; next: WizardStage | null }
  | { kind: "stepDone"; next: WizardStage }
  | { kind: "finishing" }
  | { kind: "done" }
  | { kind: "unfinished" };

const PUSHES = [
  { name: "up", deg: 90 },
  { name: "right", deg: 0 },
  { name: "down", deg: -90 },
  { name: "left", deg: 180 },
];
const LOCKS = [
  { code: 0, label: "full" },
  { code: 1, label: "half" },
  { code: 2, label: "short" },
];
const TURNS_PER_DIR = 6;
const PULLS_PER_LOCK = 12;

function describeReading(r?: CalibrationReading): string {
  if (!r) return "Not read yet";
  if (r.isCollecting) return "Calibration in progress…";
  const v = r.values;
  if (r.target === "leftTrigger" || r.target === "rightTrigger") {
    const names = ["rest", "short", "half", "full"];
    return v.map((n, i) => `${names[i] ?? i}: ${n}`).join(" · ");
  }
  return v.length === 4 ? `X ${v[0]}–${v[1]}, Y ${v[2]}–${v[3]}` : v.join(" ");
}

export const CalibrationAndController: React.FC = () => {
  const { state, busy, readController, writeName, resetAllSlots, readCalibrations, stopLiveCapture } = useElite();
  const [nameDraft, setNameDraft] = useState(state.controllerName);

  // Calibration wizard state
  const [calTarget, setCalTarget] = useState<CalTarget | null>(null);
  const [stage, setStage] = useState<WizardStage>({ kind: "idle" });
  const [before, setBefore] = useState<CalibrationReading | null>(null);
  const [after, setAfter] = useState<CalibrationReading | null>(null);
  const [calError, setCalError] = useState<string | null>(null);
  const [count, setCount] = useState(0);

  const lastAngleRef = useRef<number | null>(null);
  const pulledRef = useRef(false);
  const restingTimerRef = useRef<number | null>(null);
  const prevARef = useRef(false);
  const wizardSessionRef = useRef(0);

  useEffect(() => {
    setNameDraft(state.controllerName);
  }, [state.controllerName]);

  useEffect(() => {
    return () => {
      wizardSessionRef.current += 1;
      if (restingTimerRef.current) window.clearTimeout(restingTimerRef.current);
      api.stopLiveCapture();
    };
  }, []);

  const clearMotion = () => {
    setCount(0);
    lastAngleRef.current = null;
    pulledRef.current = false;
    if (restingTimerRef.current) {
      window.clearTimeout(restingTimerRef.current);
      restingTimerRef.current = null;
    }
  };

  const finishCalibration = async (target: CalTarget, sessionId: number) => {
    if (wizardSessionRef.current !== sessionId) return;
    setStage({ kind: "finishing" });
    await api.calibrationPulse(30, 300);
    if (wizardSessionRef.current !== sessionId) return;
    try {
      let reading: CalibrationReading | undefined;
      for (let i = 0; i < 5; i++) {
        const res = await api.calibrationRead(target);
        if (wizardSessionRef.current !== sessionId) return;
        if (!res.ok || !res.reading) throw new Error(res.error ?? "Failed reading calibration.");
        reading = res.reading;
        if (!reading.isCollecting) break;
        await new Promise((r) => setTimeout(r, 500));
        if (wizardSessionRef.current !== sessionId) return;
      }
      if (!reading || reading.isCollecting) {
        setStage({ kind: "unfinished" });
        return;
      }
      setAfter(reading);
      setStage({ kind: "done" });
      for (let i = 0; i < 2; i++) {
        await new Promise((r) => setTimeout(r, 200));
        if (wizardSessionRef.current !== sessionId) return;
        await api.calibrationPulse(30, 250);
        if (wizardSessionRef.current !== sessionId) return;
      }
      await stopLiveCapture();
    } catch (err) {
      if (wizardSessionRef.current !== sessionId) return;
      setCalError(String(err));
      setStage({ kind: "unfinished" });
    }
  };

  const startWizard = async (target: CalTarget) => {
    const sessionId = ++wizardSessionRef.current;
    setCalTarget(target);
    setCalError(null);
    setAfter(null);
    clearMotion();
    setStage({ kind: "starting" });
    const prevRes = await api.calibrationRead(target);
    if (wizardSessionRef.current !== sessionId) return;
    if (prevRes.ok && prevRes.reading) setBefore(prevRes.reading);

    const startRes = await api.calibrationStart(target);
    if (wizardSessionRef.current !== sessionId) {
      if (startRes.ok) await stopLiveCapture();
      return;
    }
    if (!startRes.ok) {
      setCalError(startRes.error ?? "Failed to start calibration.");
      setStage({ kind: "idle" });
      setCalTarget(null);
      return;
    }
    const isTrig = target === "leftTrigger" || target === "rightTrigger";
    setStage(isTrig ? { kind: "setLock", index: 0 } : { kind: "clockwise" });
  };

  const currentLockCode =
    calTarget === "leftTrigger"
      ? state.input.leftTriggerStopCode
      : calTarget === "rightTrigger"
      ? state.input.rightTriggerStopCode
      : null;

  // Process live 0x0C input samples during calibration wizard
  useEffect(() => {
    if (!calTarget || stage.kind === "idle" || stage.kind === "starting" || stage.kind === "finishing" || stage.kind === "done" || stage.kind === "unfinished") {
      return;
    }

    const inp = state.input;
    const isTrig = calTarget === "leftTrigger" || calTarget === "rightTrigger";

    // Allow pressing A directly on the captured Elite 2 to advance stepDone / setLock!
    const aPressed = inp.buttons.includes("a");
    if (aPressed && !prevARef.current) {
      if (stage.kind === "stepDone") {
        clearMotion();
        setStage(stage.next);
        prevARef.current = aPressed;
        return;
      }
      if (stage.kind === "setLock" && currentLockCode === LOCKS[stage.index].code) {
        clearMotion();
        setStage({ kind: "pulls", index: stage.index });
        prevARef.current = aPressed;
        return;
      }
    }
    prevARef.current = aPressed;

    const rawX = calTarget === "leftStick" ? inp.rawLeftStickX : inp.rawRightStickX;
    const rawY = calTarget === "leftStick" ? inp.rawLeftStickY : inp.rawRightStickY;
    const rawTrig = calTarget === "leftTrigger" ? inp.rawLeftTrigger : inp.rawRightTrigger;
    const x = rawX / 32767;
    const y = rawY / 32767;
    const radius = Math.hypot(x, y);

    const completeStep = (next: WizardStage | null) => {
      clearMotion();
      setStage({ kind: "letGo", next });
    };

    if (stage.kind === "clockwise" || stage.kind === "counterClockwise") {
      if (radius < 0.6) {
        lastAngleRef.current = null;
        return;
      }
      const angle = Math.atan2(y, x);
      if (lastAngleRef.current !== null) {
        let delta = angle - lastAngleRef.current;
        if (delta > Math.PI) delta -= Math.PI * 2;
        if (delta < -Math.PI) delta += Math.PI * 2;
        const turn = (stage.kind === "clockwise" ? -delta : delta) / (Math.PI * 2);
        setCount((prev) => {
          const nextVal = Math.max(0, prev + turn);
          if (nextVal >= TURNS_PER_DIR) {
            completeStep(stage.kind === "clockwise" ? { kind: "counterClockwise" } : { kind: "push", index: 0 });
          }
          return nextVal;
        });
      }
      lastAngleRef.current = angle;
    } else if (stage.kind === "push") {
      const wanted = (PUSHES[stage.index].deg * Math.PI) / 180;
      let off = Math.abs(Math.atan2(y, x) - wanted);
      if (off > Math.PI) off = Math.PI * 2 - off;
      if (radius >= 0.9 && off <= Math.PI / 6) {
        completeStep(stage.index + 1 < PUSHES.length ? { kind: "push", index: stage.index + 1 } : null);
      }
    } else if (stage.kind === "pulls") {
      if (currentLockCode !== null && currentLockCode !== LOCKS[stage.index].code) return;
      if (rawTrig >= 900) pulledRef.current = true;
      if (pulledRef.current && rawTrig <= 100) {
        pulledRef.current = false;
        setCount((prev) => {
          const nextVal = prev + 1;
          if (nextVal >= PULLS_PER_LOCK) {
            completeStep(stage.index + 1 < LOCKS.length ? { kind: "pulls", index: stage.index + 1 } : null);
          }
          return nextVal;
        });
      }
    } else if (stage.kind === "letGo") {
      const resting = isTrig ? rawTrig <= 100 : radius < 0.2;
      if (resting && restingTimerRef.current === null) {
        const nextStage = stage.next;
        const sessionId = wizardSessionRef.current;
        restingTimerRef.current = window.setTimeout(async () => {
          restingTimerRef.current = null;
          if (wizardSessionRef.current !== sessionId) return;
          if (!nextStage) {
            await finishCalibration(calTarget, sessionId);
            return;
          }
          await api.calibrationPulse(10, 300);
          if (wizardSessionRef.current !== sessionId) return;
          if (nextStage.kind === "push") {
            setStage(nextStage);
          } else if (nextStage.kind === "pulls") {
            setStage({ kind: "setLock", index: nextStage.index });
          } else {
            setStage({ kind: "stepDone", next: nextStage });
          }
        }, 500);
      } else if (!resting && restingTimerRef.current !== null) {
        window.clearTimeout(restingTimerRef.current);
        restingTimerRef.current = null;
      }
    }
  }, [state.input, stage, calTarget, currentLockCode]);

  const renderWizardInstruction = () => {
    if (!calTarget || stage.kind === "idle") return null;
    const tLabel = TARGETS.find((t) => t.key === calTarget)?.label ?? calTarget;
    let headline = "";
    let detail = "";
    if (stage.kind === "starting") headline = `Starting ${tLabel} calibration…`;
    else if (stage.kind === "clockwise") {
      headline = "Circle the stick CLOCKWISE around its outer edge.";
      detail = `${Math.min(Math.floor(count), TURNS_PER_DIR)} / ${TURNS_PER_DIR} circles`;
    } else if (stage.kind === "counterClockwise") {
      headline = "Now circle the stick COUNTER-CLOCKWISE.";
      detail = `${Math.min(Math.floor(count), TURNS_PER_DIR)} / ${TURNS_PER_DIR} circles`;
    } else if (stage.kind === "push") {
      headline = `Push the stick ${PUSHES[stage.index].name.toUpperCase()} as far as it goes.`;
      detail = `Direction ${stage.index + 1} of 4`;
    } else if (stage.kind === "setLock") {
      const lock = LOCKS[stage.index];
      headline = `Set the physical hair trigger lock switch to ${lock.label.toUpperCase()}.`;
      detail =
        currentLockCode === lock.code
          ? `Lock is on ${lock.label}. Press A on the controller (or Next below) to start pulling.`
          : "Move the switch on the back of the controller until detected.";
    } else if (stage.kind === "pulls") {
      const lock = LOCKS[stage.index];
      headline = `With the lock on ${lock.label.toUpperCase()}, pull trigger fully and release.`;
      detail = `${Math.floor(count)} / ${PULLS_PER_LOCK} pulls`;
    } else if (stage.kind === "letGo") {
      headline = "Let go and keep still…";
    } else if (stage.kind === "stepDone") {
      headline = "Step complete! Press A on the controller (or Next below) to continue.";
    } else if (stage.kind === "finishing") {
      headline = "Storing calibration to controller flash…";
    } else if (stage.kind === "done") {
      headline = "Calibration complete and saved!";
      detail = `Before: ${describeReading(before ?? undefined)} → After: ${describeReading(after ?? undefined)}`;
    } else if (stage.kind === "unfinished") {
      headline = "The controller is still waiting for part of the movement. Start over and complete every step.";
    }

    return (
      <div
        style={{
          background: "rgba(46, 230, 82, 0.1)",
          border: "1px solid rgba(46, 230, 82, 0.5)",
          borderRadius: 8,
          padding: 12,
          marginBottom: 12,
        }}
      >
        <div style={{ fontWeight: 700, fontSize: 15, marginBottom: 4 }}>{headline}</div>
        {detail && <div style={{ fontSize: 12, color: "#cfd8e3", marginBottom: 8 }}>{detail}</div>}
        <Focusable flow-children="horizontal" style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          {stage.kind === "stepDone" && (
            <DialogButton
              onClick={() => {
                clearMotion();
                setStage(stage.next);
              }}
              style={{ width: "auto", padding: "6px 14px", background: "#1b8a3a" }}
            >
              Next Step
            </DialogButton>
          )}
          {stage.kind === "setLock" && (
            <DialogButton
              disabled={currentLockCode !== LOCKS[stage.index].code}
              onClick={() => {
                clearMotion();
                setStage({ kind: "pulls", index: stage.index });
              }}
              style={{ width: "auto", padding: "6px 14px", background: "#1b8a3a" }}
            >
              Next (Lock Ready)
            </DialogButton>
          )}
          <DialogButton
            onClick={async () => {
              wizardSessionRef.current += 1;
              clearMotion();
              setStage({ kind: "idle" });
              setCalTarget(null);
              setCalError(null);
              await stopLiveCapture();
            }}
            style={{ width: "auto", padding: "6px 14px" }}
          >
            {stage.kind === "done" ? "Done" : "Close Wizard & Release USB"}
          </DialogButton>
        </Focusable>
      </div>
    );
  };

  return (
    <div style={{ paddingBottom: 32 }}>
      <WaitingDefaultBanner />

      <PanelSection title="Controller Info & Name">
        <PanelSectionRow>
          <div style={{ fontSize: 12, color: "#b8c2d0", lineHeight: 1.6 }}>
            <div>
              <strong>Connection:</strong>{" "}
              {state.presence.usbConnected
                ? `USB Wired (${state.presence.kernelDriver ?? "no driver bound"})`
                : state.presence.bluetoothConnected
                ? "Bluetooth detected — plug in USB cable to configure"
                : "Not connected"}
            </div>
            <div>
              <strong>Firmware:</strong> {state.deviceInfo?.firmware ?? "Read controller to inspect"} ·{" "}
              <strong>Serial:</strong> {state.presence.serial ?? "—"}
            </div>
            <div>
              <strong>Battery:</strong> {state.battery?.label ?? "—"} ·{" "}
              <strong>Active Slot:</strong>{" "}
              {state.activeSlot === null
                ? "—"
                : state.activeSlot === 0
                ? "Profile 0 (Default)"
                : `Profile ${state.activeSlot}`}
            </div>
          </div>
        </PanelSectionRow>

        <PanelSectionRow>
          <ButtonItem
            layout="below"
            disabled={Boolean(busy) || !state.presence.usbConnected}
            onClick={readController}
          >
            Refresh / Read Controller Now
          </ButtonItem>
        </PanelSectionRow>

        <PanelSectionRow>
          <TextField
            label="Controller Name (max 15 characters)"
            value={nameDraft}
            onChange={(e) => setNameDraft(e.target.value)}
          />
        </PanelSectionRow>

        <PanelSectionRow>
          <ButtonItem
            layout="below"
            disabled={Boolean(busy) || !state.presence.usbConnected || !nameDraft.trim()}
            onClick={() => writeName(nameDraft.trim())}
          >
            Save Controller Name
          </ButtonItem>
        </PanelSectionRow>
      </PanelSection>

      <PanelSection title="Hardware Calibration (0x1E)">
        <PanelSectionRow>
          <div style={{ fontSize: 12, color: "#b8c2d0", lineHeight: 1.45 }}>
            Reads and recalibrates raw 12-bit sensor bounds stored inside the controller firmware (same 0x1E sequence
            as the Windows Xbox Accessories app).
          </div>
        </PanelSectionRow>

        <PanelSectionRow>
          <ButtonItem
            layout="below"
            disabled={Boolean(busy) || !state.presence.usbConnected}
            onClick={readCalibrations}
          >
            Read Stored Sensor Calibrations
          </ButtonItem>
        </PanelSectionRow>

        {calError && (
          <PanelSectionRow>
            <div
              style={{
                background: "rgba(255, 80, 80, 0.14)",
                border: "1px solid rgba(255, 110, 110, 0.45)",
                borderRadius: 6,
                padding: 10,
                fontSize: 12,
                color: "#ffb4b4",
              }}
            >
              {calError}
            </div>
          </PanelSectionRow>
        )}

        {renderWizardInstruction()}

        {TARGETS.map((t) => (
          <PanelSectionRow key={t.key}>
            <ButtonItem
              layout="below"
              label={t.label}
              description={describeReading(state.calibrations[t.key])}
              disabled={Boolean(busy) || !state.presence.usbConnected || stage.kind !== "idle"}
              onClick={() => startWizard(t.key)}
            >
              Calibrate {t.label}
            </ButtonItem>
          </PanelSectionRow>
        ))}
      </PanelSection>

      <PanelSection title="Factory Reset">
        <PanelSectionRow>
          <ButtonItem
            layout="below"
            disabled={Boolean(busy) || !state.presence.usbConnected}
            onClick={() => resetAllSlots(true)}
          >
            Reset All 3 Controller Profiles to Defaults (11% Dead Zone)
          </ButtonItem>
        </PanelSectionRow>
      </PanelSection>
    </div>
  );
};
