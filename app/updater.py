"""Verified GitHub portable updates; blocking functions belong on a worker thread.

No process is launched or stopped here. The caller must close the old application
and release its single-instance lock before launching the path returned by prepare.
The existing installation and its user data are never modified or copied.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import tempfile
from urllib.parse import urlsplit
from urllib.error import HTTPError
from urllib.request import Request
import zipfile

try:
    from .version import REPOSITORY, VERSION
except ImportError:
    from version import REPOSITORY, VERSION

API_URL = f'https://api.github.com/repos/{REPOSITORY}/releases/latest'
MAX_DOWNLOAD = 2 * 1024**3
MAX_EXPANDED = 6 * 1024**3
MAX_FILES = 30000
CHUNK_SIZE = 1024 * 1024
TIMEOUT = 30
_SEMVER = re.compile(r'(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)\Z')
_CDN_HOSTS = {'github.com', 'release-assets.githubusercontent.com',
              'objects.githubusercontent.com'}


class UpdateError(ValueError):
    """An untrusted or incomplete update was rejected."""


def _version(value):
    if not isinstance(value, str) or not _SEMVER.fullmatch(value):
        raise UpdateError('只支持正式版本号 major.minor.patch')
    return tuple(map(int, value.split('.')))


def _url(value, *, path=None, hosts=None):
    if not isinstance(value, str):
        raise UpdateError('更新地址无效')
    parsed = urlsplit(value)
    try:
        valid_port = parsed.port in (None, 443)
    except ValueError:
        valid_port = False
    if (parsed.scheme != 'https' or parsed.hostname not in (hosts or {'github.com'})
            or parsed.username or parsed.password or not valid_port
            or parsed.fragment or (path is not None and parsed.path != path)):
        raise UpdateError('更新地址不是受信任的 GitHub HTTPS 地址')
    return value


def _open(url):
    # urllib validates TLS normally; validate every redirect before following it.
    from urllib.request import HTTPRedirectHandler, build_opener

    class Redirects(HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            _url(newurl, hosts=_CDN_HOSTS | {'api.github.com'})
            return super().redirect_request(req, fp, code, msg, headers, newurl)

    request = Request(url, headers={'User-Agent': f'GuangXuan/{VERSION}',
                                  'Accept': 'application/vnd.github+json'})
    return build_opener(Redirects()).open(request, timeout=TIMEOUT)


def _read(url, limit):
    with _open(url) as response:
        _url(response.geturl(), hosts=_CDN_HOSTS | {'api.github.com'})
        data = response.read(limit + 1)
    if len(data) > limit:
        raise UpdateError('更新元数据超过大小限制')
    return data


def _asset(value, name, tag):
    if not isinstance(value, dict) or value.get('name') != name:
        raise UpdateError('发布缺少所需安装包或校验文件')
    size = value.get('size')
    if type(size) is not int or not 0 < size <= MAX_DOWNLOAD:
        raise UpdateError('发布资产大小无效或超过限制')
    url = value.get('browser_download_url', value.get('url'))
    _url(url, path=f'/{REPOSITORY}/releases/download/{tag}/{name}')
    return {'name': name, 'url': url, 'size': size}


def check(current_version=VERSION):
    """Fetch latest stable release metadata; return a JSON-serializable dict."""
    current = _version(current_version)
    try:
        release = json.loads(_read(API_URL, 2 * 1024 * 1024))
    except HTTPError as exc:
        if exc.code == 404:
            return {'current': current_version, 'latest': current_version,
                    'available': False, 'tag': 'v' + current_version,
                    'url': f'https://github.com/{REPOSITORY}/releases',
                    'notes': '尚无正式版本发布', 'status': 'no_release'}
        raise
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise UpdateError('GitHub 发布响应不是有效 JSON') from exc
    if not isinstance(release, dict) or release.get('draft') or release.get('prerelease'):
        raise UpdateError('发布不是正式版本')
    tag = release.get('tag_name', '')
    latest = tag[1:] if isinstance(tag, str) and tag.startswith('v') else ''
    parsed = _version(latest)
    page = _url(release.get('html_url'), path=f'/{REPOSITORY}/releases/tag/{tag}')
    name = f'GuangXuan-{latest}-win64.zip'
    assets = release.get('assets')
    if not isinstance(assets, list):
        raise UpdateError('发布资产列表无效')
    selected = {}
    for asset in assets:
        if isinstance(asset, dict) and asset.get('name') in {name, name + '.sha256', name[:-4] + '.sha256'}:
            if asset['name'] in selected:
                raise UpdateError('发布资产名称重复')
            selected[asset['name']] = asset
    archive = _asset(selected.get(name), name, tag)
    checksum_name = name + '.sha256' if name + '.sha256' in selected else name[:-4] + '.sha256'
    checksum = _asset(selected.get(checksum_name), checksum_name, tag)
    if checksum['size'] > 4096:
        raise UpdateError('校验文件超过大小限制')
    return {'current': current_version, 'latest': latest, 'available': parsed > current,
            'tag': tag, 'url': page, 'notes': str(release.get('body') or ''),
            'asset': archive, 'checksum': checksum}


def cache_dir():
    """Per-user download cache; never inside the portable application."""
    base = os.environ.get('LOCALAPPDATA')
    return (Path(base) if base else Path.home() / 'AppData' / 'Local') / 'GuangXuan' / 'Updates'


def _download(asset, destination, expected, progress):
    digest = hashlib.sha256()
    count = 0
    with _open(asset['url']) as response, destination.open('wb') as output:
        _url(response.geturl(), hosts=_CDN_HOSTS)
        length = response.headers.get('Content-Length')
        if length is not None and (not length.isdigit() or int(length) != asset['size']):
            raise UpdateError('下载长度与发布信息不符')
        while True:
            chunk = response.read(CHUNK_SIZE)
            if not chunk:
                break
            count += len(chunk)
            if count > asset['size'] or count > MAX_DOWNLOAD:
                raise UpdateError('下载超过大小限制')
            digest.update(chunk)
            output.write(chunk)
            if progress:
                progress(count, asset['size'])
    if count != asset['size']:
        raise UpdateError('安装包下载不完整')
    if digest.hexdigest().lower() != expected.lower():
        raise UpdateError('安装包 SHA256 校验失败')


def _extract(archive, destination, root_name):
    """Validate the entire Windows-targeted archive before writing any members."""
    with zipfile.ZipFile(archive) as bundle:
        infos = bundle.infolist()
        if len(infos) > MAX_FILES or sum(i.file_size for i in infos) > MAX_EXPANDED:
            raise UpdateError('安装包解压大小超过限制')
        paths, seen = [], set()
        for info in infos:
            raw = info.filename
            parts = PurePosixPath(raw).parts
            if (not parts or raw.startswith(('/', '\\')) or '\\' in raw or '\x00' in raw
                    or any(p in ('.', '..') or ':' in p or p.endswith((' ', '.'))
                           for p in raw.rstrip('/').split('/'))):
                raise UpdateError('安装包包含不安全路径')
            if parts[0] == root_name:
                parts = parts[1:]
            if not parts:
                continue
            for part in parts:
                if any(ord(char) < 32 or char in '<>"|?*' for char in part):
                    raise UpdateError('安装包包含 Windows 无效路径')
                stem = part.split('.')[0].upper()
                if stem in {'CON', 'PRN', 'AUX', 'NUL'} or re.fullmatch(r'(COM|LPT)[1-9]', stem):
                    raise UpdateError('安装包包含 Windows 保留路径')
            key = '/'.join(parts).casefold()
            if key in seen:
                raise UpdateError('安装包包含重复路径')
            seen.add(key)
            mode = info.external_attr >> 16
            if stat.S_ISLNK(mode) or (stat.S_IFMT(mode) not in (0, stat.S_IFREG, stat.S_IFDIR)):
                raise UpdateError('安装包包含链接或特殊文件')
            if any(p.casefold() in {'settings.json', 'gallery.db', 'qa', 'userdata'} for p in parts):
                raise UpdateError('安装包包含用户数据')
            paths.append((info, parts))
        for info, parts in paths:
            target = destination.joinpath(*parts)
            if info.is_dir():
                target.mkdir(parents=True, exist_ok=True)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                with bundle.open(info) as source, target.open('xb') as output:
                    shutil.copyfileobj(source, output, CHUNK_SIZE)
    for required in ('光选.exe', 'runtime/pythonw.exe', 'app/desktop.py', 'app/version.py'):
        item = destination / required
        if not item.is_file() or not item.stat().st_size:
            raise UpdateError('安装包缺少必要文件: ' + required)


def prepare(release, current_root, progress=None):
    """Download, verify, and stage a side-by-side installation; return its exe.

    progress(downloaded_bytes, total_bytes) executes on the calling worker thread.
    No existing version directory is overwritten, even for the same version.
    """
    latest = release['latest']
    _version(latest)
    if _version(latest) <= _version(VERSION):
        raise UpdateError('目标版本不是较新版本')
    tag = 'v' + latest
    if release.get('tag') != tag:
        raise UpdateError('发布版本和标签不一致')
    _url(release.get('url'), path=f'/{REPOSITORY}/releases/tag/{tag}')
    name = f'GuangXuan-{latest}-win64.zip'
    asset = _asset(release.get('asset'), name, tag)
    checksum_value = release.get('checksum', {})
    checksum_name = checksum_value.get('name') if isinstance(checksum_value, dict) else ''
    if checksum_name not in (name + '.sha256', name[:-4] + '.sha256'):
        raise UpdateError('校验文件名称无效')
    checksum = _asset(checksum_value, checksum_name, tag)
    raw = _read(checksum['url'], 4096)
    try:
        text = raw.decode('ascii').strip()
    except UnicodeError as exc:
        raise UpdateError('SHA256 文件格式无效') from exc
    match = re.fullmatch(r'([a-fA-F0-9]{64})(?:[ \t]+\*?([^\r\n]+))?', text)
    if not match or (match[2] is not None and match[2] != name):
        raise UpdateError('SHA256 文件格式或文件名无效')
    current = Path(current_root).resolve(strict=True)
    if not current.is_dir():
        raise UpdateError('当前 portable 目录无效')
    root_name = name[:-4]
    target = current.parent / root_name
    # A previously prepared version may still be in use or contain user files.
    # Keep it untouched and choose a fresh parallel installation on every retry.
    suffix = 1
    while target.exists() or target.is_symlink():
        target = current.parent / (root_name + '-' + str(suffix))
        suffix += 1
    cache = cache_dir()
    cache.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='download-', dir=cache) as download_dir:
        archive = Path(download_dir) / name
        _download(asset, archive, match[1], progress)
        stage = Path(tempfile.mkdtemp(prefix='.gx-update-', dir=current.parent))
        try:
            _extract(archive, stage, root_name)
            # On Windows rename fails rather than replacing an existing directory.
            if target.exists() or target.is_symlink():
                raise UpdateError('新版目录已存在')
            stage.rename(target)
        finally:
            if stage.exists():
                shutil.rmtree(stage)
    return target / '光选.exe'
