"""Persistent profile library storage with .elitesetup / .eliteprofile import/export."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import os
import shutil
import tempfile
from typing import Callable, Optional
import uuid

from .profile import EliteProfile


def makedirs_owned(path: str, on_create: Optional[Callable[[str], None]] = None) -> None:
    missing: list[str] = []
    cur = os.path.abspath(path)
    while cur and not os.path.lexists(cur):
        missing.append(cur)
        parent = os.path.dirname(cur)
        if parent == cur:
            break
        cur = parent
    for directory in reversed(missing):
        try:
            os.mkdir(directory)
        except FileExistsError:
            continue
        if on_create is not None:
            on_create(directory)


class ProfileLibrary:
    def __init__(self, settings_dir: str, on_create: Optional[Callable[[str], None]] = None) -> None:
        self.settings_dir = settings_dir
        self._on_create = on_create
        self.file_path = os.path.join(settings_dir, "profiles.json")
        self.profiles: list[EliteProfile] = []
        self.slot_assignments: dict[int, str] = {}
        self.load()

    def load(self) -> None:
        self.profiles = []
        self.slot_assignments = {}
        if not os.path.isfile(self.file_path):
            return
        try:
            with open(self.file_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            for item in data.get("profiles", []):
                self.profiles.append(EliteProfile.from_dict(item))
            raw_assign = data.get("slotAssignments") or {}
            for k, v in raw_assign.items():
                slot = int(k)
                if slot in (1, 2, 3) and isinstance(v, str):
                    self.slot_assignments[slot] = v
        except Exception:
            # Preserve unreadable file as backup so next save doesn't clobber it.
            stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
            backup = os.path.join(self.settings_dir, f"profiles.unreadable-{stamp}.json")
            try:
                flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
                if hasattr(os, "O_NOFOLLOW"):
                    flags |= os.O_NOFOLLOW
                fd = os.open(backup, flags, 0o644)
                with open(self.file_path, "rb") as src, os.fdopen(fd, "wb") as dst:
                    shutil.copyfileobj(src, dst)
                if self._on_create is not None:
                    self._on_create(backup)
            except OSError:
                pass

    def save(self) -> None:
        makedirs_owned(self.settings_dir, self._on_create)
        payload = {
            "profiles": [p.to_dict() for p in self.profiles],
            "slotAssignments": {str(k): v for k, v in self.slot_assignments.items()},
        }
        fd, tmp_path = tempfile.mkstemp(dir=self.settings_dir, prefix="profiles.", suffix=".tmp")
        try:
            os.fchmod(fd, 0o644)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(payload, f, indent=2, sort_keys=True)
            if self._on_create is not None:
                self._on_create(tmp_path)
            os.replace(tmp_path, self.file_path)
        except Exception:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
            raise

    def get(self, profile_id: str) -> Optional[EliteProfile]:
        for p in self.profiles:
            if p.id == profile_id:
                return p
        return None

    def upsert(self, profile: EliteProfile) -> EliteProfile:
        profile.modified = datetime.now(timezone.utc).isoformat()
        for idx, existing in enumerate(self.profiles):
            if existing.id == profile.id:
                self.profiles[idx] = profile
                self.save()
                return profile
        self.profiles.append(profile)
        self.save()
        return profile

    def create_default(self, name: str = "New Profile") -> EliteProfile:
        profile = EliteProfile.factory_default(name=name)
        self.profiles.append(profile)
        self.save()
        return profile

    def duplicate(self, profile_id: str, new_name: Optional[str] = None) -> Optional[EliteProfile]:
        src = self.get(profile_id)
        if src is None:
            return None
        cloned = EliteProfile.from_dict(src.to_dict())
        cloned.id = str(uuid.uuid4())
        cloned.name = new_name or f"{src.name} Copy"
        cloned.modified = datetime.now(timezone.utc).isoformat()
        self.profiles.append(cloned)
        self.save()
        return cloned

    def rename(self, profile_id: str, new_name: str) -> Optional[EliteProfile]:
        target = self.get(profile_id)
        if target is None:
            return None
        target.name = new_name.strip() or target.name
        target.modified = datetime.now(timezone.utc).isoformat()
        self.save()
        return target

    def delete(self, profile_id: str) -> bool:
        before = len(self.profiles)
        self.profiles = [p for p in self.profiles if p.id != profile_id]
        if len(self.profiles) == before:
            return False
        self.slot_assignments = {s: pid for s, pid in self.slot_assignments.items() if pid != profile_id}
        self.save()
        return True

    def record_slot_assignment(self, slot: int, profile_id: Optional[str]) -> None:
        if slot not in (1, 2, 3):
            return
        if profile_id is None:
            self.slot_assignments.pop(slot, None)
        else:
            self.slot_assignments[slot] = profile_id
        self.save()

    def export_profile_json(self, profile: EliteProfile) -> str:
        return json.dumps(profile.to_dict(), indent=2, sort_keys=True)

    def import_profile_json(self, raw_json: str) -> EliteProfile:
        data = json.loads(raw_json)
        profile = EliteProfile.from_dict(data)
        profile.id = str(uuid.uuid4())
        profile.modified = datetime.now(timezone.utc).isoformat()
        self.profiles.append(profile)
        self.save()
        return profile

    def to_dict(self) -> dict:
        return {
            "profiles": [p.to_dict() for p in self.profiles],
            "slotAssignments": {str(k): v for k, v in self.slot_assignments.items()},
        }
