"""Private, identity-scoped diary response files with atomic replacement."""
import hashlib
import json
import logging
import os
from pathlib import Path
import tempfile
import time

logger = logging.getLogger(__name__)


class DiaryCache:
    def __init__(self, directory: str | Path):
        self.directory = Path(directory).absolute()

    def scope(self, school, user, locale):
        identity = json.dumps([str(school), user, locale], ensure_ascii=False)
        return self.directory / hashlib.sha256(identity.encode()).hexdigest()

    def read(self, school, user, locale, day, ttl):
        if not ttl:
            return None
        path = self.scope(school, user, locale) / f'{day.isoformat()}.json'
        try:
            entry = json.loads(path.read_text())
            age = time.time() - entry['saved_at']
            if entry['version'] != 1 or not 0 <= age < ttl:
                return None
            payload = entry['payload']
            if not isinstance(payload, dict) or not isinstance(payload.get('data'), list):
                return None
            return payload, age
        except (OSError, ValueError, KeyError, TypeError):
            return None

    def write(self, school, user, locale, day, payload):
        temporary = None
        try:
            directory = self.scope(school, user, locale)
            directory.mkdir(parents=True, exist_ok=True, mode=0o700)
            with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=directory,
                                             suffix='.tmp', delete=False) as handle:
                temporary = Path(handle.name)
                json.dump({'version': 1, 'saved_at': time.time(), 'payload': payload}, handle,
                          ensure_ascii=False)
            os.replace(temporary, directory / f'{day.isoformat()}.json')
        except (OSError, ValueError, TypeError):
            logger.warning('Could not save diary cache')
        finally:
            if temporary is not None:
                try:
                    temporary.unlink(missing_ok=True)
                except OSError:
                    logger.warning('Could not remove temporary diary cache file')

    def clear(self, school, user, locale):
        try:
            for path in self.scope(school, user, locale).glob('*.json'):
                path.unlink(missing_ok=True)
        except OSError:
            logger.warning('Could not clear diary cache')
