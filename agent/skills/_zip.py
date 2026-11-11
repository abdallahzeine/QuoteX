"""In-memory ZIP inspection with bounded member reads; no extraction."""
from io import BytesIO
import stat
import zlib
import struct
from zipfile import ZipFile, BadZipFile, LargeZipFile, ZIP_STORED, ZIP_DEFLATED
from agent.conf import agent_conf
from ._paths import reference_path
from .importer import SkillImportError


def read_entries(data):
    try:
        with ZipFile(BytesIO(data)) as archive:
            return _read(archive)
    except (BadZipFile, LargeZipFile, RuntimeError, NotImplementedError, EOFError,
            OSError, ValueError, UnicodeError, zlib.error) as error:
        raise SkillImportError(f"Invalid ZIP: {error}") from error


def _ignorable(name):
    """Archive-tool litter (macOS Finder): never part of a skill, never inspected."""
    parts = name.rstrip('/').split('/')
    return parts[0] == '__MACOSX' or parts[-1] == '.DS_Store'


def _named(name, error):
    """The message of ``error`` led by the entry it is about (once)."""
    message = str(error) or type(error).__name__
    if isinstance(error, UnicodeDecodeError):
        message = "not valid UTF-8 text"
    shown = name if name.isprintable() else repr(name)
    return message if shown in message else f"{shown}: {message}"


def _check_entry(info, seen):
    name = info.orig_filename
    clean = name[:-1] if info.is_dir() else name
    # Validate SKILL.md separately because reference paths reserve that basename.
    reference_path(clean + '/entry' if clean.split('/')[-1].lower() == 'skill.md' else clean)
    if stat.S_ISLNK(info.external_attr >> 16) or info.flag_bits & 1:
        raise ValueError("symlinks and encrypted members are forbidden")
    if info.compress_type not in (ZIP_STORED, ZIP_DEFLATED):
        raise ValueError("unsupported ZIP compression")
    if name in seen:
        raise ValueError("duplicate ZIP member")
    seen.add(name)


def _read(archive):
    limits = agent_conf.SKILLS
    infos = [i for i in archive.infolist() if not _ignorable(i.orig_filename)]
    members, seen = [], set()
    for info in infos:
        try:
            _check_entry(info, seen)
        except ValueError as error:
            raise ValueError(_named(info.orig_filename, error)) from error
        if not info.is_dir():
            members.append(info)
    if len(members) > limits['max_files'] + 1:
        raise ValueError("Too many reference files")
    skills = [i for i in members if i.filename.split('/')[-1].lower() == 'skill.md']
    if len(skills) != 1 or len(skills[0].filename.split('/')) > 2:
        found = ', '.join(i.orig_filename for i in skills) or 'none'
        raise ValueError(f"ZIP must contain exactly one root or single-folder SKILL.md "
                         f"(found: {found})")
    skill = skills[0]
    prefix = skill.filename[:-len(skill.filename.split('/')[-1])]
    outside = [i.orig_filename for i in infos
               if prefix and not i.filename.startswith(prefix) and i.filename != prefix]
    if outside:
        raise ValueError(f"{outside[0]}: entry is outside the skill folder {prefix!r}")
    result, total = {}, 0
    for info in members:
        path = 'SKILL.md' if info is skill else reference_path(info.filename[len(prefix):])
        budget = min(limits['max_file_bytes'], limits['max_total_bytes'] - total)
        if info.file_size > budget:
            raise ValueError(f"{path}: uncompressed byte limit exceeded")
        try:
            content = _member_bytes(archive, info, budget)
            if len(content) > budget:
                raise ValueError("actual byte limit exceeded")
            total += len(content)
            text = content.decode('utf-8')
            if '\x00' in text:
                raise ValueError("expected text without NUL")
        except (ValueError, UnicodeError, zlib.error, BadZipFile, LargeZipFile, EOFError,
                NotImplementedError, RuntimeError) as error:
            raise ValueError(_named(path, error)) from error
        result[path] = text
    return result


def _member_bytes(archive, info, budget):
    # ZipExtFile caps output at the declared size. Independently check the actual
    # deflate stream so forged sizes/CRCs cannot hide additional expanded data.
    with archive.open(info):
        pass  # validates local name, flags and overlapping members
    stream = archive.fp
    stream.seek(info.header_offset)
    header = stream.read(30)
    name_size, extra_size = struct.unpack_from('<HH', header, 26)
    stream.seek(name_size + extra_size, 1)
    decoder = zlib.decompressobj(-15) if info.compress_type == ZIP_DEFLATED else None
    chunks, size, remaining, crc = [], 0, info.compress_size, 0
    while remaining:
        chunk = stream.read(min(65536, remaining))
        if not chunk:
            raise ValueError("Truncated compressed member")
        remaining -= len(chunk)
        expanded = decoder.decompress(chunk, budget + 1 - size) if decoder else chunk
        size += len(expanded)
        if size > budget or (decoder and decoder.unconsumed_tail):
            raise ValueError("Actual uncompressed byte limit exceeded")
        crc = zlib.crc32(expanded, crc)
        chunks.append(expanded)
    if decoder and (not decoder.eof or decoder.unused_data):
        raise ValueError("Invalid compressed member boundary")
    if size != info.file_size or crc != info.CRC:
        raise ValueError("Member size or CRC differs from actual data")
    return b''.join(chunks)
