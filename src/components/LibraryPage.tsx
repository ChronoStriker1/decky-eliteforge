import React, { useEffect, useState } from "react";
import { openFilePicker, FileSelectionType } from "@decky/api";
import { ButtonItem, DialogButton, Focusable, PanelSection, PanelSectionRow } from "@decky/ui";
import { api } from "../api";
import { useElite } from "../state/EliteContext";
import { cloneProfile, EliteProfile, rgbToCss, summarizePaddles } from "../types";
import { ProfileEditor } from "./ProfileEditor";
import { WaitingDefaultBanner } from "./WaitingDefaultBanner";

export const LibraryPage: React.FC = () => {
  const {
    state,
    createLibraryProfile,
    saveLibraryProfile,
    duplicateLibraryProfile,
    deleteLibraryProfile,
    importProfileFile,
    saveSlot,
  } = useElite();

  const [editingId, setEditingId] = useState<string | null>(null);
  const [draft, setDraft] = useState<EliteProfile | null>(null);
  const [exportFiles, setExportFiles] = useState<{ name: string; path: string }[]>([]);

  const loadExports = async () => {
    const res = await api.listExportFiles();
    if (res.ok && res.files) setExportFiles(res.files);
  };

  useEffect(() => {
    loadExports();
  }, []);

  const openEditor = (p: EliteProfile) => {
    setEditingId(p.id);
    setDraft(cloneProfile(p));
  };

  const handleBrowseImport = async () => {
    try {
      const listed = await api.listExportFiles();
      const startPath = (listed.ok && listed.startDir) || state.exportDir || "/home";
      const res = await openFilePicker(
        FileSelectionType.FILE,
        startPath,
        true,
        true,
        undefined,
        ["elitesetup", "eliteprofile", "xbe2profile", "json"]
      );
      if (res?.path) {
        const imported = await importProfileFile(res.path);
        if (imported) openEditor(imported);
      }
    } catch {
      // User cancelled picker
    }
  };

  if (editingId && draft) {
    return (
      <div>
        <div style={{ marginBottom: 10 }}>
          <Focusable>
            <DialogButton
              onClick={() => {
                setEditingId(null);
                setDraft(null);
              }}
              style={{ width: "auto", padding: "6px 14px" }}
            >
              ← Back to Profile Library
            </DialogButton>
          </Focusable>
        </div>
        <ProfileEditor
          profile={draft}
          mode="library"
          onChange={setDraft}
          onSaveLibrary={async () => {
            const saved = await saveLibraryProfile(draft);
            if (saved) setDraft(cloneProfile(saved));
          }}
          onWriteLibraryToSlot={async (slot) => {
            await saveLibraryProfile(draft);
            await saveSlot(slot, draft, draft.id);
          }}
          onDuplicateLibrary={async () => {
            const dup = await duplicateLibraryProfile(draft.id);
            if (dup) openEditor(dup);
          }}
          onDeleteLibrary={async () => {
            const ok = await deleteLibraryProfile(draft.id);
            if (ok) {
              setEditingId(null);
              setDraft(null);
            }
          }}
        />
      </div>
    );
  }

  return (
    <div style={{ paddingBottom: 32 }}>
      <WaitingDefaultBanner />

      <PanelSection title="Profile Library">
        <PanelSectionRow>
          <div style={{ fontSize: 12, color: "#b8c2d0", lineHeight: 1.45 }}>
            Save reusable setups on your BC-250 and write them to Slot 1, 2, or 3 anytime. Compatible with macOS
            EliteForge <code>.elitesetup</code> / <code>.eliteprofile</code> JSON files.
          </div>
        </PanelSectionRow>

        <PanelSectionRow>
          <Focusable flow-children="horizontal" style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
            <DialogButton
              onClick={async () => {
                const created = await createLibraryProfile(`Setup ${state.library.profiles.length + 1}`);
                if (created) openEditor(created);
              }}
              style={{ width: "auto", padding: "8px 14px", background: "#1b8a3a" }}
            >
              + New Profile
            </DialogButton>
            <DialogButton onClick={handleBrowseImport} style={{ width: "auto", padding: "8px 14px" }}>
              Import File…
            </DialogButton>
          </Focusable>
        </PanelSectionRow>

        {state.library.profiles.length === 0 ? (
          <PanelSectionRow>
            <div style={{ fontSize: 13, color: "#8f99a8", padding: "8px 0" }}>
              No saved profiles yet. Create a new profile, import an <code>.elitesetup</code> file from macOS
              EliteForge, or save a copy from Controller Slots 1–3.
            </div>
          </PanelSectionRow>
        ) : (
          state.library.profiles.map((p) => (
            <PanelSectionRow key={p.id}>
              <ButtonItem
                layout="below"
                label={
                  <span style={{ display: "inline-flex", alignItems: "center", gap: 8 }}>
                    <span
                      style={{
                        width: 10,
                        height: 10,
                        borderRadius: "50%",
                        background: rgbToCss(p.light.color, p.light.brightness),
                        display: "inline-block",
                      }}
                    />
                    {p.name}
                  </span>
                }
                description={summarizePaddles(p)}
                onClick={() => openEditor(p)}
              >
                Edit / Write to Controller
              </ButtonItem>
            </PanelSectionRow>
          ))
        )}
      </PanelSection>

      {exportFiles.length > 0 && (
        <PanelSection title={`Quick Import from ${state.exportDir || "~/EliteForgeProfiles"}`}>
          {exportFiles.map((f) => (
            <PanelSectionRow key={f.path}>
              <ButtonItem
                layout="below"
                label={f.name}
                onClick={async () => {
                  const imp = await importProfileFile(f.path);
                  if (imp) openEditor(imp);
                }}
              >
                Import into Library
              </ButtonItem>
            </PanelSectionRow>
          ))}
        </PanelSection>
      )}
    </div>
  );
};
