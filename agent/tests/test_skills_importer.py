"""Bounded upload attacks; never extract or execute uploaded files."""
import struct
import warnings
from io import BytesIO
from unittest.mock import patch
from zipfile import ZipInfo, ZipFile
from django.test import SimpleTestCase, override_settings
from agent.skills.importer import read_upload, validate_bundle, SkillBundle, SkillImportError
from agent.tests.skills_support import archive, markdown, parsed


class SkillUploadTests(SimpleTestCase):
    def setUp(self):
        super().setUp()
        # Upload parsing is in-memory. A future accidental extraction must fail before
        # any attack path can write outside a temporary test directory.
        import builtins
        original_open = builtins.open
        def read_only_open(file, mode='r', *args, **kwargs):
            if any(flag in mode for flag in 'wax+'):
                raise AssertionError('Upload parsing attempted a filesystem write')
            return original_open(file, mode, *args, **kwargs)
        guards = [patch('builtins.open', new=read_only_open)]
        guards += [patch(target, side_effect=AssertionError('Upload must not extract/write'))
                   for target in ('pathlib.Path.write_text', 'pathlib.Path.write_bytes',
                                  'os.open', 'zipfile.ZipFile.extract', 'zipfile.ZipFile.extractall')]
        for guard in guards:
            guard.start()
            self.addCleanup(guard.stop)

    def test_single_case_insensitive_utf8_skill(self):
        bundle = read_upload('sKiLl.MD', markdown(body='العربية 😀').encode())
        self.assertEqual(bundle.skill.body, 'العربية 😀')
        self.assertEqual(dict(bundle.files), {})

    def test_unknown_filename_and_non_utf8_single_upload_rejected(self):
        for filename, data in [('instructions.md', markdown().encode()),
                               ('SKILL.md', b'\xff\xfe')]:
            with self.subTest(filename=filename), self.assertRaises(SkillImportError):
                read_upload(filename, data)

    def test_import_preserves_extra_yaml_metadata(self):
        text = markdown().replace('---\nBODY', 'license: MIT\ntags: [quotes, retail]\n---\nBODY')
        bundle = read_upload('SKILL.md', text.encode())
        self.assertEqual(bundle.skill.metadata, {'license': 'MIT', 'tags': ['quotes', 'retail']})

    def test_skill_md_bytes_also_obey_file_budget(self):
        # Metadata is not part of the 50,000-character body allowance.
        text = markdown().replace('---\nBODY', 'extra: ' + 'x' * (200 * 1024) + '\n---\nBODY')
        with self.assertRaises(SkillImportError):
            read_upload('SKILL.md', text.encode())

    def test_fifty_references_plus_skill_md_are_allowed(self):
        entries = [('SKILL.md', markdown())] + [(f'{i}.md', 'text') for i in range(50)]
        self.assertEqual(len(read_upload('fixture.zip', archive(entries)).files), 50)

    def test_bundle_rejects_nontext_or_nul_reference(self):
        for content in (b'bytes-not-text', 'binary\x00text'):
            with self.subTest(content=repr(content)), self.assertRaises(SkillImportError):
                validate_bundle(SkillBundle(parsed(), {'ref': content}))

    def test_bundle_nul_path_rejected(self):
        with self.assertRaises(SkillImportError):
            validate_bundle(SkillBundle(parsed(), {'nul\x00.md': 'text'}))

    def test_root_and_one_folder_layout(self):
        for prefix in ('', 'different-folder-name/'):
            with self.subTest(prefix=prefix):
                bundle = read_upload('fixture.zip', archive([
                    (prefix+'SKILL.md', markdown()), (prefix+'refs/guide.md', 'عربي')]))
                self.assertEqual(bundle.skill.name, 'fixture-skill')
                self.assertEqual(dict(bundle.files), {'refs/guide.md': 'عربي'})

    def test_script_is_text_and_nothing_is_extracted_or_executed(self):
        script = 'import os\nos.system("echo forbidden")\nraise RuntimeError("executed")'
        with patch('os.system', side_effect=AssertionError('executed')), \
             patch('subprocess.Popen', side_effect=AssertionError('spawned')), \
             patch.object(ZipFile, 'extractall', side_effect=AssertionError('extracted')), \
             patch.object(ZipFile, 'extract', side_effect=AssertionError('extracted')):
            bundle = read_upload('fixture.zip', archive([
                ('SKILL.md', markdown()), ('scripts/probe.py', script)]))
        self.assertEqual(bundle.files['scripts/probe.py'], script)

    def test_duplicate_zip_names_rejected(self):
        with warnings.catch_warnings():
            warnings.simplefilter('ignore', UserWarning)
            data = archive([('SKILL.md', markdown()), ('ref.md', 'one'), ('ref.md', 'two')])
        self.reject(data)

    def test_symlink_entry_rejected(self):
        link = ZipInfo('escape.md')
        link.create_system = 3
        link.external_attr = (0o120777 << 16)
        self.reject(archive([('SKILL.md', markdown()), (link, '../outside')]))

    def test_nul_path_in_raw_archive_rejected(self):
        # ZipInfo truncates NUL names; mutate same-length local AND central names instead.
        data = archive([('SKILL.md', markdown()), ('nulX.md', 'text')])
        self.reject(data.replace(b'nulX.md', b'nul\x00.md'))

    def test_forged_uncompressed_size_is_not_trusted(self):
        data = bytearray(archive([('SKILL.md', markdown()), ('large.md', 'x' * 4096)]))
        offset = data.find(b'PK\x01\x02')
        offset = data.find(b'PK\x01\x02', offset + 4)
        struct.pack_into('<I', data, offset + 24, 1)
        with override_settings(AGENT={'SKILLS': {'max_file_bytes': 1024}}):
            self.reject(bytes(data))

    def test_compressed_expansion_budget(self):
        data = archive([('SKILL.md', markdown()), ('a.md', 'x' * 2048), ('b.md', 'y' * 2048)])
        self.assertLess(len(data), 1024)
        with override_settings(AGENT={'SKILLS': {'max_total_bytes': 3000}}):
            self.reject(data)

    def test_configured_limits_applied_to_upload(self):
        for limits, entries in [
            ({'max_files': 1}, [('a', 'a'), ('b', 'b')]),
            ({'max_file_bytes': 256}, [('a', 'ع' * 129)]),
            ({'max_total_bytes': 600}, [('a', 'a' * 350), ('b', 'b' * 350)]),
            ({'max_body_chars': 3}, []), ({'max_description_chars': 3}, [])]:
            with self.subTest(limits=limits), override_settings(AGENT={'SKILLS': limits}):
                self.reject(archive([('SKILL.md', markdown())] + entries))

    def test_default_limits(self):
        for files in ({str(i): 'x' for i in range(51)},
                      {'large': 'x' * (200 * 1024 + 1)},
                      {str(i): 'x' * (200 * 1024) for i in range(11)}):
            with self.subTest(count=len(files)):
                with self.assertRaises(SkillImportError):
                    validate_bundle(SkillBundle(parsed(), files))

    def test_valid_file_count_and_byte_boundary(self):
        validate_bundle(SkillBundle(parsed(), {str(i): 'ع' for i in range(50)}))
        validate_bundle(SkillBundle(parsed(), {'boundary': 'ع' * (100 * 1024)}))

    def test_invalid_skill_wrapped_as_import_error(self):
        for text in ('no front matter', markdown(description='x' * 1025), markdown(body='x' * 50001)):
            with self.subTest(length=len(text)), self.assertRaises(SkillImportError):
                read_upload('SKILL.md', text.encode())

    def test_directory_entries_do_not_count_as_references(self):
        entries = [('folder/', ''), ('folder/refs/', ''), ('folder/SKILL.md', markdown())]
        entries += [(f'folder/refs/{i}.md', 'x') for i in range(50)]
        self.assertEqual(len(read_upload('fixture.zip', archive(entries)).files), 50)

    def test_container_overhead_is_not_uncompressed_budget(self):
        from agent.skills.parser import render_skill_md
        text = render_skill_md(parsed())
        data = archive([('SKILL.md', text), ('ref.md', 'x')])
        budget = len(text.encode()) + 1
        self.assertGreater(len(data), budget)
        with override_settings(AGENT={'SKILLS': {'max_total_bytes': budget}}):
            self.assertEqual(read_upload('fixture.zip', data).files, {'ref.md': 'x'})

    def test_direct_bundle_counts_canonical_skill_bytes_in_total(self):
        from agent.skills.parser import render_skill_md
        budget = len(render_skill_md(parsed()).encode())
        with override_settings(AGENT={'SKILLS': {'max_total_bytes': budget}}):
            validate_bundle(SkillBundle(parsed()))
            with self.assertRaises(SkillImportError):
                validate_bundle(SkillBundle(parsed(), {'ref.md': 'x'}))

    def test_forged_size_and_matching_prefix_crc_still_rejected(self):
        import zlib
        data = bytearray(archive([('SKILL.md', markdown()), ('large.md', 'x' * 4096)]))
        offset = data.find(b'PK\x01\x02')
        offset = data.find(b'PK\x01\x02', offset + 4)
        struct.pack_into('<I', data, offset + 24, 1)
        struct.pack_into('<I', data, offset + 16, zlib.crc32(b'x'))
        self.reject(bytes(data))

    def reject(self, data):
        with self.assertRaises(SkillImportError) as error:
            read_upload('fixture.zip', data)
        self.assertTrue(str(error.exception))


def unsafe_path(path):
    def test(self):
        self.reject(archive([('SKILL.md', markdown()), (path, 'not allowed')]))
        with self.assertRaises(SkillImportError):
            validate_bundle(SkillBundle(parsed(), {path: 'not allowed'}))
    return test


for label, path in {'absolute': '/outside.md', 'traversal': '../outside.md',
                    'inner_traversal': 'refs/../../outside.md', 'backslash': 'refs\\x.md',
                    'drive': 'C:/outside.md', 'drive_relative': 'C:outside.md',
                    'unc': '\\\\server\\share.md'}.items():
    setattr(SkillUploadTests, 'test_path_' + label, unsafe_path(path))


def bad_archive(entries):
    def test(self):
        self.reject(archive(entries))
    return test


for label, entries in {
    'no_skill': [('reference.md', 'text')],
    'multiple_roots': [('a/SKILL.md', markdown()), ('b/SKILL.md', markdown(name='second'))],
    'nested_skill': [('SKILL.md', markdown()), ('refs/SKILL.md', markdown())],
    'case_collision': [('SKILL.md', markdown()), ('skill.MD', markdown())],
    'outside_folder': [('folder/SKILL.md', markdown()), ('outside.md', 'outside')],
    'ambiguous_reference': [('SKILL.md', markdown()), ('a.md', 'one'), ('./a.md', 'two')],
    'binary': [('SKILL.md', markdown()), ('binary', b'\x00\xff\x01')],
    'invalid_utf8': [('SKILL.md', b'\xff\xfe')],
}.items():
    setattr(SkillUploadTests, 'test_archive_' + label, bad_archive(entries))


def corrupt(data):
    def test(self):
        self.reject(data)
    return test


for label, data in {'garbage': b'not a zip', 'truncated': archive([('SKILL.md', markdown())])[:-15]}.items():
    setattr(SkillUploadTests, 'test_corrupt_' + label, corrupt(data))


class SkillLimitBoundaryTests(SimpleTestCase):
    """Each limit is exact both ways, measured on what the user uploaded."""

    @staticmethod
    def limits(**changes):
        return override_settings(AGENT={'SKILLS': changes})

    def test_single_skill_md_of_exactly_the_file_limit_without_newline(self):
        text = markdown().rstrip('\n').encode()
        with self.limits(max_file_bytes=len(text)):
            self.assertEqual(read_upload('SKILL.md', text).skill.body, 'BODY-ORCHID-731')
        with self.limits(max_file_bytes=len(text) - 1), self.assertRaises(SkillImportError):
            read_upload('SKILL.md', text)

    def test_zip_member_skill_md_of_exactly_the_limits_without_newline(self):
        text = markdown().rstrip('\n').encode()
        data = archive([('SKILL.md', text)])
        with self.limits(max_file_bytes=len(text), max_total_bytes=len(text)):
            self.assertEqual(read_upload('fixture.zip', data).skill.body, 'BODY-ORCHID-731')
        for changes in ({'max_file_bytes': len(text) - 1}, {'max_total_bytes': len(text) - 1}):
            with self.subTest(changes=changes), self.limits(**changes), \
                    self.assertRaises(SkillImportError):
                read_upload('fixture.zip', data)

    def test_total_limit_is_exact_for_skill_md_plus_files(self):
        text = markdown().rstrip('\n').encode()
        data = archive([('SKILL.md', text), ('ref.md', 'x' * 50)])
        with self.limits(max_total_bytes=len(text) + 50):
            self.assertEqual(len(read_upload('fixture.zip', data).files), 1)
        with self.limits(max_total_bytes=len(text) + 49), self.assertRaises(SkillImportError):
            read_upload('fixture.zip', data)

    def test_stored_zip_at_the_content_limit_is_not_refused_for_container_overhead(self):
        from zipfile import ZIP_STORED
        text = markdown().rstrip('\n').encode()
        data = archive([('SKILL.md', text), ('refs/a.md', 'a' * 900)], compression=ZIP_STORED)
        total = len(text) + 900
        self.assertGreater(len(data), total)
        with self.limits(max_total_bytes=total):
            self.assertEqual(read_upload('fixture.zip', data).files, {'refs/a.md': 'a' * 900})

    def test_a_zip_far_above_the_transport_cap_is_refused_before_inspection(self):
        data = archive([('SKILL.md', markdown())]) + b'\0' * (400 * 1024)
        with self.limits(max_total_bytes=1000), patch('agent.skills._zip.read_entries') as read:
            with self.assertRaises(SkillImportError):
                read_upload('fixture.zip', data)
            read.assert_not_called()

    def test_zip_errors_name_the_offending_file(self):
        for entries, name in [([('SKILL.md', markdown()), ('refs/bad.md', b'\xff\xfe')], 'refs/bad.md'),
                              ([('SKILL.md', b'\xff\xfe')], 'SKILL.md'),
                              ([('SKILL.md', markdown()), ('refs/nul.md', 'a\x00b')], 'refs/nul.md')]:
            with self.subTest(name=name), self.assertRaises(SkillImportError) as error:
                read_upload('fixture.zip', archive(entries))
            self.assertIn(name, str(error.exception))


BAD_NAMES = {'newline': 'refs/a\nb.md', 'carriage_return': 'refs/a\rb.md', 'tab': 'refs/a\tb.md',
             'bidi_override': 'refs/‮evil.md', 'zero_width': 'refs/a​b.md',
             'line_separator': 'refs/a b.md', 'delete': 'refs/a\x7fb.md',
             'reserved_con': 'CON', 'reserved_lower_nul': 'refs/nul', 'reserved_with_ext': 'refs/NUL.txt',
             'reserved_com1': 'COM1.md', 'reserved_lpt9': 'lpt9', 'reserved_dir': 'aux/readme.md',
             'trailing_dot': 'refs/notes.', 'trailing_space': 'refs/notes ',
             'dir_trailing_dot': 'refs./a.md', 'dir_trailing_space': 'refs /a.md'}
GOOD_NAMES = ['refs/console.md', 'communicate.md', 'conf.txt', 'a.b.c', '.hidden', 'my file.md',
              'refs/عربي.md', 'com10.md', 'refs/lpt.md', 'notes-1_final.v2.md']


class SkillPathNameTests(SimpleTestCase):
    def test_every_creating_path_rejects_control_reserved_and_trailing_names(self):
        for label, path in BAD_NAMES.items():
            with self.subTest(label=label):
                with self.assertRaises(SkillImportError) as error:
                    validate_bundle(SkillBundle(parsed(), {path: 'text'}))
                self.assertTrue(str(error.exception))
                with self.assertRaises(SkillImportError):
                    read_upload('fixture.zip', archive([('SKILL.md', markdown()), (path, 'text')]))

    def test_ordinary_names_stay_valid(self):
        validate_bundle(SkillBundle(parsed(), {path: 'text' for path in GOOD_NAMES}))
        bundle = read_upload('fixture.zip', archive(
            [('SKILL.md', markdown())] + [(path, 'text') for path in GOOD_NAMES]))
        self.assertEqual(set(bundle.files), set(GOOD_NAMES))

    def test_paths_that_differ_only_by_case_or_unicode_form_are_duplicates(self):
        for pair in (('refs/A.md', 'refs/a.md'), ('Readme', 'README'), ('café.md', 'café.md')):
            with self.subTest(pair=pair):
                with self.assertRaises(SkillImportError) as error:
                    validate_bundle(SkillBundle(parsed(), {pair[0]: '1', pair[1]: '2'}))
                self.assertIn('duplicate', str(error.exception).lower())
                with self.assertRaises(SkillImportError):
                    read_upload('fixture.zip', archive(
                        [('SKILL.md', markdown()), (pair[0], '1'), (pair[1], '2')]))


class SkillZipRealWorldTests(SimpleTestCase):
    APPLE_DOUBLE = b'\x00\x05\x16\x07\x00\x02\x00\x00Mac OS X        \x00\x02\x00\x00\x00\x00'

    def test_macos_finder_zip_imports_without_its_metadata_entries(self):
        for prefix in ('skill/', ''):
            with self.subTest(prefix=prefix):
                entries = [(prefix + 'SKILL.md', markdown()), (prefix + 'refs/a.md', 'text'),
                           (prefix + '.DS_Store', b'\x00\x00\x00\x01Bud1'),
                           (prefix + 'refs/.DS_Store', b'\x00\x00\x00\x01Bud1'),
                           *[('__MACOSX/' + p, '') for p in {'', prefix}],
                           ('__MACOSX/' + prefix + '._SKILL.md', self.APPLE_DOUBLE),
                           ('__MACOSX/' + prefix + 'refs/._a.md', self.APPLE_DOUBLE),
                           (prefix + 'refs/deeper/.DS_Store', b'\x00\x00\x00\x01Bud1')]
                bundle = read_upload('fixture.zip', archive(entries))
                self.assertEqual(dict(bundle.files), {'refs/a.md': 'text'})
                self.assertEqual(bundle.skill.body, 'BODY-ORCHID-731')

    def test_metadata_entries_do_not_count_against_the_file_limit_or_skill_md_rule(self):
        entries = [('SKILL.md', markdown())] + [(f'{i}.md', 'x') for i in range(50)]
        entries += [(f'__MACOSX/._{i}.md', self.APPLE_DOUBLE) for i in range(10)]
        entries += [('__MACOSX/._SKILL.md', self.APPLE_DOUBLE)]
        self.assertEqual(len(read_upload('fixture.zip', archive(entries)).files), 50)

    def test_only_the_exact_metadata_names_are_skipped(self):
        entries = [('SKILL.md', markdown()), ('refs/.DS_Store.md', 'kept'),
                   ('__MACOSX.md', 'kept too'), ('notes/__MACOSX/x.md', 'kept as well')]
        self.assertEqual(set(read_upload('fixture.zip', archive(entries)).files),
                         {'refs/.DS_Store.md', '__MACOSX.md', 'notes/__MACOSX/x.md'})

    def test_a_metadata_entry_cannot_smuggle_a_bad_path_into_the_skill(self):
        entries = [('SKILL.md', markdown()), ('__MACOSX/../escape.md', 'x')]
        self.assertEqual(dict(read_upload('fixture.zip', archive(entries)).files), {})

    def test_errors_name_the_offending_entry(self):
        link = ZipInfo('escape.md')
        link.create_system = 3
        link.external_attr = (0o120777 << 16)
        with warnings.catch_warnings():
            warnings.simplefilter('ignore', UserWarning)
            duplicate = archive([('SKILL.md', markdown()), ('twice.md', '1'), ('twice.md', '2')])
        cases = {'escape.md': archive([('SKILL.md', markdown()), (link, '../outside')]),
                 'twice.md': duplicate,
                 'outside.md': archive([('folder/SKILL.md', markdown()), ('outside.md', 'x')]),
                 'x.md': archive([('SKILL.md', markdown()), ('refs\\x.md', 'x')]),
                 'big.md': archive([('SKILL.md', markdown()), ('big.md', 'x' * 300_000)])}
        for name, data in cases.items():
            with self.subTest(name=name), self.assertRaises(SkillImportError) as error:
                read_upload('fixture.zip', data)
            self.assertIn(name, str(error.exception))
