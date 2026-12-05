"""Atomic downloads of signed homework attachment URLs."""

import logging
import re
import tempfile
from pathlib import Path

import requests

from .errors import NetworkError, http_error
from .models import Attachment

logger = logging.getLogger(__name__)


def safe_filename(value: str) -> str:
    """Keep a single portable name; never trust paths supplied by the API."""
    value = value.replace('\\', '/').rsplit('/', 1)[-1]
    value = re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_', value).strip(' .')
    if not value:
        value = 'attachment'
    reserved = {'CON', 'PRN', 'AUX', 'NUL'} | {f'{prefix}{i}' for prefix in ('COM', 'LPT') for i in range(1, 10)}
    if value.split('.', 1)[0].upper() in reserved:
        value = '_' + value
    # Leave room for collision suffixes on filesystems with a 255-byte limit.
    if len(value.encode('utf-8')) > 220:
        suffix = Path(value).suffix
        suffix = suffix if len(suffix.encode('utf-8')) <= 30 else ''
        stem = value[:-len(suffix)] if suffix else value
        stem = stem.encode('utf-8')[:220 - len(suffix.encode('utf-8'))].decode('utf-8', errors='ignore')
        value = stem + suffix
    return value


def _commit(temporary: Path, target: Path, overwrite: bool) -> Path:
    """Reserve a new filename exclusively so collisions never overwrite files."""
    if overwrite:
        temporary.replace(target)
        return target
    candidate = target
    counter = 2
    while True:
        try:
            with candidate.open('xb'):
                pass
        except FileExistsError:
            candidate = target.with_name(f'{target.stem} ({counter}){target.suffix}')
            counter += 1
            continue
        try:
            temporary.replace(candidate)
        except OSError:
            candidate.unlink(missing_ok=True)
            raise
        return candidate


def download_attachment(
    attachment: Attachment, folder: str | Path, *, timeout: float = 30,
    user_agent: str | None = None, overwrite: bool = False,
) -> Path:
    """Download a signed HTTPS URL without API credentials or cookies.

    Use freshly fetched attachments: the storage URL may have expired. Logs
    and network exceptions never include the signed URL or its query string.
    """
    parsed = requests.utils.urlparse(attachment.url)
    if parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError('Attachment URL must be HTTPS without embedded credentials')
    directory = Path(folder)
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / safe_filename(attachment.name)
    temporary = None
    headers = {'Accept': '*/*'}
    if user_agent:
        headers['User-Agent'] = user_agent
    logger.info('Downloading homework attachment %s', target.name)
    try:
        try:
            # Storage links carry their own signatures; never copy API headers.
            with requests.get(attachment.url, headers=headers, timeout=timeout, stream=True) as response:
                if not response.ok:
                    raise http_error(response.status_code, response.headers)
                with tempfile.NamedTemporaryFile(dir=directory, suffix='.part', delete=False) as handle:
                    temporary = Path(handle.name)
                    for chunk in response.iter_content(chunk_size=64 * 1024):
                        if chunk:
                            handle.write(chunk)
            saved = _commit(temporary, target, overwrite)
        except requests.RequestException:
            raise NetworkError(message='Attachment download failed; no partial file was saved') from None
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    logger.info('Saved homework attachment to %s', saved)
    return saved
