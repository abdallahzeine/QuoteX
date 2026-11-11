"""Phase 6 fixtures. No skill services, memory or web facilities are replaced."""
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

from django.test import TestCase
from agent.models import Skill, SkillFile
from agent.skills import registry
from agent.skills.parser import ParsedSkill
from agent.tests.support import make_user, tool_context, CompactionSpy, replace_function
from agent.tests.web_support import block_network
from agent.tools.base import validate_arguments
from agent.tools.skill_tools import TOOLS


def markdown(name='fixture-skill', description='Fixture instructions', body='BODY-ORCHID-731'):
    return f'---\nname: {name}\ndescription: {description}\n---\n{body}\n'


def parsed(**changes):
    return ParsedSkill(**({'name': 'fixture-skill', 'description': 'Fixture instructions',
                          'body': 'BODY-ORCHID-731'} | changes))


def archive(entries, compression=ZIP_DEFLATED):
    stream = BytesIO()
    with ZipFile(stream, 'w', compression=compression) as output:
        for path, text in entries:
            if isinstance(path, str) and chr(92) in path:
                # Windows ZipInfo normalizes backslashes; retain the attack bytes.
                entry = ZipInfo(path)
                entry.filename = entry.orig_filename = path
                entry.compress_type = compression
                path = entry
            output.writestr(path, text.encode('utf-8') if isinstance(text, str) else text)
    return stream.getvalue()


class SkillsCase(TestCase):
    block_real_network = True

    def setUp(self):
        super().setUp()
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        guard = patch.object(registry, 'BUILTIN_DIR', self.root / 'builtin')
        guard.start()
        self.addCleanup(guard.stop)
        registry.BUILTIN_DIR.mkdir()
        self.user = make_user()
        self.staff = make_user(staff=True)
        if self.block_real_network:
            block_network(self)

    def builtin(self, name='fixture-skill', **changes):
        folder = registry.BUILTIN_DIR / name
        folder.mkdir()
        (folder / 'SKILL.md').write_text(markdown(name=name, **changes), encoding='utf-8')
        (folder / 'reference.md').write_text('REFERENCE-AMBER-992', encoding='utf-8')
        return folder

    def stored(self, **changes):
        row = Skill.objects.create(**({'name': 'fixture-skill', 'description': 'Fixture instructions',
                                      'body': 'BODY-ORCHID-731', 'created_by': self.staff} | changes))
        SkillFile.objects.create(skill=row, path='reference.md', content='REFERENCE-AMBER-992')
        return row

    def call(self, name, args):
        tool = next(t for t in TOOLS if t.name == name)
        validate_arguments(tool.input_schema, args)
        return tool.handler(tool_context(self.user), args)


def isolate_compaction(testcase):
    replace_function(testcase, 'agent.runtime.compaction', 'compact', CompactionSpy())
