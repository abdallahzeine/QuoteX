"""One canonical relative path contract for uploads, storage and builtin reads."""
import unicodedata
from pathlib import PurePosixPath

# Windows treats these names (with or without an extension) as devices.
_RESERVED = frozenset({'CON', 'PRN', 'AUX', 'NUL',
                       *(f'COM{i}' for i in range(1, 10)), *(f'LPT{i}' for i in range(1, 10))})
# Control, format (bidi overrides, zero-width), surrogate, line and paragraph separators.
_INVISIBLE = frozenset({'Cc', 'Cf', 'Cs', 'Zl', 'Zp'})


def _reason(path):
    """Why ``path`` is not a canonical reference path, or None."""
    if not isinstance(path, str) or not path:
        return "expected a non-empty text path"
    if len(path) > 255:
        return "longer than 255 characters"
    if any(unicodedata.category(c) in _INVISIBLE for c in path):
        return "contains a control, line-break or invisible formatting character"
    if any(c in path for c in ("\\", ":")):
        return "contains a backslash or colon"
    if path.startswith('/') or any(p in ('', '.', '..') for p in path.split('/')):
        return "is absolute or has an empty, '.' or '..' segment"
    for segment in path.split('/'):
        if segment != segment.rstrip(' .'):
            return f"segment {segment!r} ends with a space or dot"
        if segment.split('.')[0].rstrip().upper() in _RESERVED:
            return f"segment {segment!r} is a reserved Windows device name"
    if PurePosixPath(path).name.lower() == 'skill.md':
        return "uses the reserved name SKILL.md"
    return None


def reference_path(path):
    reason = _reason(path)
    if reason:
        raise ValueError(f"Invalid reference path {str(path)[:80]!r}: {reason}")
    return path


def path_key(path):
    """Paths with the same key collide on a case-insensitive or normalising file system."""
    return unicodedata.normalize('NFC', path).casefold()


def contained(root, path):
    target = root / path
    if not target.resolve().is_relative_to(root.resolve()):
        raise ValueError("Path escapes the skill folder")
    return target
