"""One canonical relative path contract for uploads, storage and builtin reads."""
from pathlib import PurePosixPath


def reference_path(path):
    if (not isinstance(path, str) or not path or len(path) > 255
            or any(c in path for c in ("\\", ":", "\x00"))
            or path.startswith('/') or any(p in ('', '.', '..') for p in path.split('/'))
            or PurePosixPath(path).name.lower() == 'skill.md'):
        raise ValueError("Expected a canonical relative reference path, excluding SKILL.md")
    return path


def contained(root, path):
    target = root / path
    if not target.resolve().is_relative_to(root.resolve()):
        raise ValueError("Path escapes the skill folder")
    return target
