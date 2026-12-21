from __future__ import annotations

import io
import zipfile
from typing import Any

from app.policy import validate_patch_path


def build_zip_bytes(files: list[dict[str, Any]]) -> bytes:
    """Pack validated candidate files into an in-memory ZIP archive."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, mode="w", compression=zipfile.ZIP_DEFLATED) as archive:
        for item in files:
            raw_path = str(item.get("path", ""))
            normalized = validate_patch_path(raw_path)
            content = str(item.get("content", ""))
            archive.writestr(normalized, content.encode("utf-8"))
    return buffer.getvalue()
