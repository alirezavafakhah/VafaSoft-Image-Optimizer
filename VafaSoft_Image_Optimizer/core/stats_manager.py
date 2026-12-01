"""
VafaSoft Image Optimizer Pro - Persistent Lifetime Compression Statistics
Stores total compressed file count and total freed space (bytes) in stats.dat
alongside the application entry point / executable.
"""

from __future__ import annotations
import json
import os
import threading
from pathlib import Path
from typing import Optional, Tuple

from core.settings_manager import get_app_base_dir


class StatsManager:
    """Thread-safe persistent statistics manager backed by stats.dat."""

    _instance: Optional["StatsManager"] = None
    _lock = threading.Lock()

    def __init__(self, stats_path: Optional[Path] = None):
        if stats_path is None:
            self.stats_path = get_app_base_dir() / "stats.dat"
        else:
            self.stats_path = Path(stats_path)
            self.stats_path.parent.mkdir(parents=True, exist_ok=True)

        self._total_files: int = 0
        self._total_saved_bytes: int = 0
        self._last_mtime_ns: int = 0
        self._load()

    @classmethod
    def instance(cls, stats_path: Optional[Path] = None) -> "StatsManager":
        with cls._lock:
            if cls._instance is None:
                cls._instance = StatsManager(stats_path)
            return cls._instance

    def _load(self) -> None:
        if not self.stats_path.is_file():
            return
        try:
            st = self.stats_path.stat()
            if st.st_mtime_ns == self._last_mtime_ns:
                return
            raw = self.stats_path.read_text(encoding="utf-8")
            data = json.loads(raw)
            self._total_files = max(0, int(data.get("total_files", 0)))
            self._total_saved_bytes = max(0, int(data.get("total_saved_bytes", 0)))
            self._last_mtime_ns = st.st_mtime_ns
        except Exception:
            pass

    def _save(self) -> None:
        tmp_path = self.stats_path.with_suffix(".dat.tmp")
        payload = json.dumps(
            {
                "total_files": self._total_files,
                "total_saved_bytes": self._total_saved_bytes,
            },
            indent=2,
        )
        tmp_path.write_text(payload, encoding="utf-8")
        os.replace(tmp_path, self.stats_path)

    def record_compression(self, saved_bytes: int, files_count: int = 1) -> Tuple[int, int]:
        """Records compressed file(s) and freed space, persisting atomically to stats.dat."""
        with self._lock:
            self._load()
            self._total_files += max(0, int(files_count))
            self._total_saved_bytes += max(0, int(saved_bytes))
            try:
                self._save()
                if self.stats_path.is_file():
                    self._last_mtime_ns = self.stats_path.stat().st_mtime_ns
            except Exception:
                pass
            return self._total_files, self._total_saved_bytes

    def get_stats(self) -> Tuple[int, int]:
        """Returns (total_files_compressed, total_saved_bytes), syncing across processes."""
        with self._lock:
            self._load()
            return self._total_files, self._total_saved_bytes

