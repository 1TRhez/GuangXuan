"""Offline updater contract tests: no network, processes, or real installations."""
import hashlib
import io
import json
from pathlib import Path
import stat
import sys
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
import updater as u


class Response(io.BytesIO):
    def __init__(self, data, url, length=None):
        super().__init__(data)
        self.url = url
        self.headers = {} if length is None else {'Content-Length': str(length)}

    def geturl(self):
        return self.url


def metadata(version='2.4.0'):
    tag = 'v' + version
    base = f'https://github.com/{u.REPOSITORY}/releases/'
    name = f'GuangXuan-{version}-win64.zip'
    return {'tag_name': tag, 'draft': False, 'prerelease': False,
            'html_url': base + 'tag/' + tag, 'body': 'Release notes',
            'assets': [{'name': n, 'size': 100,
                        'browser_download_url': base + f'download/{tag}/' + n}
                       for n in (name, name + '.sha256')]}


def archive_bytes(entries=None):
    output = io.BytesIO()
    with zipfile.ZipFile(output, 'w') as z:
        for name, data in (entries or [('GuangXuan-2.4.0-win64/光选.exe', b'fixture-exe'),
                                      ('GuangXuan-2.4.0-win64/runtime/pythonw.exe', b'fixture-runtime'),
                                      ('GuangXuan-2.4.0-win64/app/desktop.py', b'fixture-desktop'),
                                      ('GuangXuan-2.4.0-win64/app/version.py', b'fixture')]):
            z.writestr(name, data)
    return output.getvalue()


class UpdaterTests(unittest.TestCase):
    def checked(self, raw=None, current='2.3.0'):
        raw = metadata() if raw is None else raw
        with patch.object(u, '_open', return_value=Response(json.dumps(raw).encode(), u.API_URL)):
            return u.check(current)

    def prepare_case(self, data=None, checksum=None, progress=None, existing=False):
        data = archive_bytes() if data is None else data
        raw = metadata()
        raw['assets'][0]['size'] = len(data)
        release = self.checked(raw)
        digest = checksum or hashlib.sha256(data).hexdigest()
        manifest = (digest + '  ' + release['asset']['name'] + '\n').encode()
        requests = []

        def opened(url):
            requests.append(url)
            if url == release['checksum']['url']:
                return Response(manifest, url)
            if url == release['asset']['url']:
                return Response(data, 'https://release-assets.githubusercontent.com/fixture', len(data))
            raise AssertionError('Unexpected network request')

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / 'old-portable'
            root.mkdir()
            (root / 'settings.json').write_text('private fixture')
            target = Path(temp) / 'GuangXuan-2.4.0-win64'
            if existing:
                target.mkdir()
                (target / 'keep.txt').write_text('keep')
            with patch.object(u, '_open', side_effect=opened), patch.object(u, 'cache_dir', return_value=Path(temp) / 'cache'):
                exe = u.prepare(release, root, progress)
            if existing:
                self.assertEqual((target / 'keep.txt').read_text(), 'keep')
                self.assertFalse((target / '光选.exe').exists())
                target = target.with_name(target.name + '-1')
            self.assertEqual(exe, target / '光选.exe')
            self.assertEqual(exe.read_bytes(), b'fixture-exe')
            self.assertEqual((root / 'settings.json').read_text(), 'private fixture')
            self.assertFalse((target / 'settings.json').exists())
            self.assertFalse(list((Path(temp) / 'cache').iterdir()))
            self.assertFalse(list(Path(temp).glob('.gx-update-*')))
        return requests

    def test_stable_semver_comparison(self):
        self.assertTrue(self.checked()['available'])
        self.assertFalse(self.checked(metadata('2.3.0'))['available'])
        self.assertTrue(self.checked(metadata('2.10.0'))['available'])
        self.assertFalse(self.checked(metadata('2.2.0'))['available'])
        for version in ('2.4.0-beta.1', '02.4.0', '2.4', '2.4.0+build'):
            with self.subTest(version=version), self.assertRaises(u.UpdateError):
                self.checked(metadata(version))

    def test_no_stable_release(self):
        with patch.object(u, '_open', side_effect=HTTPError(u.API_URL, 404, 'Not Found', {}, None)):
            result = u.check()
        self.assertFalse(result['available'])
        self.assertEqual(result['status'], 'no_release')

    def test_reject_foreign_or_insecure_urls(self):
        for url in ('http://github.com/1TRhez/GuangXuan/releases/tag/v2.4.0',
                    'https://github.com/other/GuangXuan/releases/tag/v2.4.0',
                    'https://github.com.evil.test/1TRhez/GuangXuan/releases/tag/v2.4.0'):
            raw = metadata()
            raw['html_url'] = url
            with self.subTest(url=url), self.assertRaises(u.UpdateError):
                self.checked(raw)
        raw = metadata()
        raw['assets'][0]['browser_download_url'] = 'https://github.com/other/repo/releases/download/v2.4.0/a.zip'
        with self.assertRaises(u.UpdateError):
            self.checked(raw)

    def test_invalid_metadata(self):
        for change in ({'prerelease': True}, {'draft': True}, {'assets': []}):
            raw = metadata()
            raw.update(change)
            with self.assertRaises(u.UpdateError):
                self.checked(raw)
        for size in (0, -1, True, u.MAX_DOWNLOAD + 1):
            raw = metadata()
            raw['assets'][0]['size'] = size
            with self.assertRaises(u.UpdateError):
                self.checked(raw)

    def test_verified_side_by_side_and_progress(self):
        progress = []
        self.assertEqual(len(self.prepare_case(progress=lambda a, b: progress.append((a, b)))), 2)
        self.assertTrue(progress)
        self.assertEqual(progress[-1][0], progress[-1][1])

    def test_checksum_failure(self):
        with self.assertRaisesRegex(u.UpdateError, 'SHA256'):
            self.prepare_case(checksum='0' * 64)

    def test_existing_directory_is_never_overwritten(self):
        self.prepare_case(existing=True)

    def test_required_installation_files(self):
        required = ('光选.exe', 'runtime/pythonw.exe', 'app/desktop.py', 'app/version.py')
        for missing in required:
            entries = [('GuangXuan-2.4.0-win64/' + name, b'fixture')
                       for name in required if name != missing]
            with self.subTest(missing=missing), self.assertRaisesRegex(u.UpdateError, '缺少必要文件'):
                self.prepare_case(archive_bytes(entries))

    def test_bad_zip_paths(self):
        for name in ('../escape.exe', '/escape.exe', 'C:/escape.exe', 'app\\escape.exe',
                     'app/../escape.exe', 'app/./escape.exe', 'NUL.txt', 'app/file:stream',
                     'app/end.', 'app/a?.exe', 'app/a\x01.exe'):
            with self.subTest(name=name), self.assertRaises(u.UpdateError):
                self.prepare_case(archive_bytes([(name, b'bad')]))

    def test_symlink_duplicate_userdata_missing_launcher(self):
        link = zipfile.ZipInfo('link')
        link.create_system = 3
        link.external_attr = (stat.S_IFLNK | 0o777) << 16
        for entries in ([(link, b'target')], [('app/A', b'a'), ('app/a', b'b')],
                        [('settings.json', b'private')], [('app/file.py', b'x')]):
            with self.subTest(entries=str(entries)), self.assertRaises(u.UpdateError):
                self.prepare_case(archive_bytes(entries))

    def test_stream_size_limits_and_truncation(self):
        asset = {'url': 'https://github.com/fixture', 'size': 3}
        for data, length in ((b'four', None), (b'a', None), (b'abc', 4)):
            with tempfile.TemporaryDirectory() as temp, patch.object(u, '_open', return_value=Response(data, asset['url'], length)):
                with self.assertRaises(u.UpdateError):
                    u._download(asset, Path(temp) / 'download', hashlib.sha256(data).hexdigest(), None)

    def test_expanded_size_limit(self):
        with patch.object(u, 'MAX_EXPANDED', 1), self.assertRaises(u.UpdateError):
            self.prepare_case()

    def test_checksum_filename_mismatch(self):
        release = self.checked()
        with patch.object(u, '_read', return_value=b'0' * 64 + b'  other.zip'):
            with self.assertRaises(u.UpdateError):
                u.prepare(release, '.')


if __name__ == '__main__':
    unittest.main()
