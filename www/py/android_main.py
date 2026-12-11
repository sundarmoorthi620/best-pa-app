"""Entry points called from Kotlin (Chaquopy)."""
import json
from pathlib import Path

from tablet_core import TabletCore

_core = None


def init(files_dir: str) -> None:
    global _core
    _core = TabletCore(Path(files_dir) / "memory")


def handle(path: str, body: str) -> str:
    try:
        data = json.loads(body or "{}")
    except ValueError:
        data = {}
    return json.dumps(_core.handle(path, data), ensure_ascii=False)
