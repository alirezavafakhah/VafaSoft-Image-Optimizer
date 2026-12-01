"""
VafaSoft Image Optimizer Pro - Profile Manager
Handles loading, saving, importing, and deleting TOML compression profiles.
"""

from __future__ import annotations
import os
import shutil
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

try:
    import tomllib
except ImportError:
    import tomli as tomllib  # type: ignore

try:
    import tomli_w
    HAS_TOMLI_W = True
except ImportError:
    HAS_TOMLI_W = False


class ProfileManager:
    """Manages compression profiles stored in config/profiles/."""

    DEFAULT_PROFILES = {
        "jpegmini_auto", "web_balanced", "telegram_fast", "under_200kb",
        "under_500kb", "resize_50_percent", "resize_50_under_200kb",
        "resize_50_under_500kb", "png_compact", "archival_hq"
    }

    def __init__(self, profiles_dir: Optional[Path] = None):
        if profiles_dir is None:
            self.profiles_dir = Path(__file__).resolve().parent.parent / "config" / "profiles"
        else:
            self.profiles_dir = Path(profiles_dir)

        self.profiles_dir.mkdir(parents=True, exist_ok=True)

    def list_profiles(self) -> List[Dict[str, Any]]:
        """Scans the profiles directory and returns a list of profile dictionaries."""
        profiles = []
        for file in sorted(self.profiles_dir.glob("*.toml")):
            try:
                with open(file, "rb") as f:
                    data = tomllib.load(f)
                data["id"] = file.stem
                data["file_path"] = str(file)
                data["is_default"] = file.stem in self.DEFAULT_PROFILES
                profiles.append(data)
            except Exception as e:
                print(f"Error loading profile {file}: {e}", file=sys.stderr)
        return profiles

    def get_profile(self, profile_id: str) -> Optional[Dict[str, Any]]:
        """Loads a profile dictionary by its identifier/file stem."""
        clean_id = Path(profile_id).stem
        path = self.profiles_dir / f"{clean_id}.toml"
        if not path.is_file():
            return None

        try:
            with open(path, "rb") as f:
                data = tomllib.load(f)
            data["id"] = clean_id
            data["file_path"] = str(path)
            data["is_default"] = clean_id in self.DEFAULT_PROFILES
            return data
        except Exception as e:
            print(f"Error reading profile {path}: {e}", file=sys.stderr)
            return None

    def save_profile(self, profile_id: str, data: Dict[str, Any]) -> Path:
        """Saves a profile to the profiles directory in TOML format."""
        clean_id = Path(profile_id).stem
        # Clean up internal non-TOML keys before saving
        data_to_save = {k: v for k, v in data.items() if k not in ("id", "file_path", "is_default")}

        dest_file = self.profiles_dir / f"{clean_id}.toml"
        self._write_toml(dest_file, data_to_save)
        return dest_file

    def delete_profile(self, profile_id: str) -> bool:
        """Deletes a profile file."""
        clean_id = Path(profile_id).stem
        path = self.profiles_dir / f"{clean_id}.toml"
        if path.is_file():
            try:
                path.unlink()
                return True
            except Exception as e:
                print(f"Error deleting profile {path}: {e}", file=sys.stderr)
                return False
        return False

    def export_profile(self, profile_id: str, dest_path: Path) -> bool:
        """Exports a profile to an external path."""
        clean_id = Path(profile_id).stem
        path = self.profiles_dir / f"{clean_id}.toml"
        if path.is_file():
            shutil.copy2(path, dest_path)
            return True
        return False

    def import_profile(self, src_path: Path) -> Optional[str]:
        """Imports an external TOML profile into the profiles directory."""
        if not src_path.is_file():
            return None
        try:
            with open(src_path, "rb") as f:
                data = tomllib.load(f)
            stem = src_path.stem
            dest = self.profiles_dir / f"{stem}.toml"
            counter = 1
            while dest.exists():
                dest = self.profiles_dir / f"{stem}_{counter}.toml"
                counter += 1
            self._write_toml(dest, data)
            return dest.stem
        except Exception as e:
            print(f"Error importing profile from {src_path}: {e}", file=sys.stderr)
            return None

    def _write_toml(self, file_path: Path, data: Dict[str, Any]) -> None:
        """Writes dictionary to TOML file with tomli_w or fallback formatter."""
        if HAS_TOMLI_W:
            with open(file_path, "wb") as f:
                tomli_w.dump(data, f)
        else:
            # Fallback pure-python simple toml writer
            lines = []
            for k, v in data.items():
                if isinstance(v, bool):
                    lines.append(f"{k} = {'true' if v else 'false'}")
                elif isinstance(v, (int, float)):
                    lines.append(f"{k} = {v}")
                elif isinstance(v, str):
                    escaped = v.replace("\\", "\\\\").replace('"', '\\"')
                    lines.append(f'{k} = "{escaped}"')
                elif isinstance(v, list):
                    items = ", ".join(f'"{x}"' if isinstance(x, str) else str(x) for x in v)
                    lines.append(f"{k} = [{items}]")
                elif isinstance(v, dict):
                    lines.append(f"\n[{k}]")
                    for subk, subv in v.items():
                        if isinstance(subv, bool):
                            lines.append(f"  {subk} = {'true' if subv else 'false'}")
                        elif isinstance(subv, (int, float)):
                            lines.append(f"  {subk} = {subv}")
                        elif isinstance(subv, str):
                            escaped = subv.replace("\\", "\\\\").replace('"', '\\"')
                            lines.append(f'  {subk} = "{escaped}"')
            content = "\n".join(lines) + "\n"
            file_path.write_text(content, encoding="utf-8")
