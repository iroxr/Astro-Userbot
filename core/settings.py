# Astro Userbot
# © جميع الحقوق محفوظة
"""Persistent settings, stored in Upstash Redis — never on GitHub.

Settings hold private identifiers, so they live in a private Redis database
reached over its REST API (UPSTASH_REDIS_REST_URL / UPSTASH_REDIS_REST_TOKEN).
There is deliberately no GitHub fallback: if Upstash is not configured or is
unreachable, loading fails loudly instead of silently writing settings to a
repository again.

One-time migration: on the first run against an empty Redis, the legacy
data/settings.json is read from the repository, written to Redis and read
back for verification before the bot starts. Once that file is deleted from
the repository the migration path is inert.
"""
import asyncio
import json
import logging
import os
import time

import aiohttp

from . import storage

log = logging.getLogger("astro.settings")

KEY = "astro:settings"
LEGACY_PATH = "data/settings.json"
DELAY = 3

_data = {}
_dirty = False
_task = None
_session = None
last_flush = 0.0
last_error = None


class SettingsError(RuntimeError):
    pass


def _config():
    url = os.getenv("UPSTASH_REDIS_REST_URL", "").strip().rstrip("/")
    token = os.getenv("UPSTASH_REDIS_REST_TOKEN", "").strip()
    if not url or not token:
        raise SettingsError(
            "UPSTASH_REDIS_REST_URL / UPSTASH_REDIS_REST_TOKEN are not set; "
            "refusing to store settings anywhere else"
        )
    return url, token


def _http():
    global _session
    if _session is None or _session.closed:
        url, token = _config()
        _session = aiohttp.ClientSession(
            base_url=url,
            timeout=aiohttp.ClientTimeout(total=30),
            headers={"Authorization": f"Bearer {token}"},
        )
    return _session


async def _command(*args):
    """Run one Redis command through the Upstash REST API, return its result."""
    last = None
    for attempt in range(3):
        try:
            async with _http().post("/", json=list(args)) as resp:
                body = await resp.json(content_type=None)
                if resp.status == 200 and isinstance(body, dict) and "result" in body:
                    return body["result"]
                if resp.status < 500:
                    raise SettingsError(f"Upstash HTTP {resp.status}")
                last = SettingsError(f"Upstash HTTP {resp.status}")
        except (aiohttp.ClientError, asyncio.TimeoutError) as exc:
            last = exc
        await asyncio.sleep(2 ** attempt)
    raise SettingsError(f"Upstash unreachable: {last}")


async def _read_remote():
    raw = await _command("GET", KEY)
    if raw is None:
        return None
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise SettingsError("stored settings are not a JSON object; refusing to overwrite")
    return data


async def _write_remote(data):
    payload = json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True)
    if await _command("SET", KEY, payload) != "OK":
        raise SettingsError("Upstash SET was not acknowledged")


async def load():
    global _data
    _config()  # fail before anything else if Upstash is not configured
    data = await _read_remote()
    if data is not None:
        _data = data
        return
    # Empty Redis: one-time migration from the legacy repository file.
    raw, _ = await storage.read(LEGACY_PATH)
    if not raw:
        _data = {}
        log.info("settings: starting empty (no Redis value, no legacy file)")
        return
    legacy = json.loads(raw)
    if not isinstance(legacy, dict):
        raise SettingsError("legacy settings are not a JSON object; refusing to migrate")
    await _write_remote(legacy)
    if await _read_remote() != legacy:
        raise SettingsError("settings migration verification failed; legacy file left untouched")
    _data = legacy
    log.info("settings: migrated %d namespace(s) from legacy file to Upstash", len(legacy))


def get(ns, key, default=None):
    return _data.get(ns, {}).get(key, default)


def set(ns, key, value):
    _data.setdefault(ns, {})[key] = value
    _touch()


def delete(ns, key):
    if _data.get(ns, {}).pop(key, None) is not None:
        _touch()


def _touch():
    global _dirty, _task
    _dirty = True
    if _task is None or _task.done():
        _task = asyncio.get_running_loop().create_task(_later())


async def _later():
    while True:
        await asyncio.sleep(DELAY)
        await flush()
        if not _dirty:
            return


def pending():
    return _dirty


async def flush():
    global _dirty, last_flush, last_error
    if not _dirty:
        return
    _dirty = False
    try:
        await _write_remote(_data)
        last_flush = time.time()
        last_error = None
    except Exception as exc:
        _dirty = True
        last_error = exc
        log.exception("settings flush failed")


async def close():
    global _session
    if _session is not None and not _session.closed:
        await _session.close()
    _session = None


class Scope:
    """Per-plugin view of the shared settings store."""

    def __init__(self, ns):
        self.ns = ns

    def get(self, key, default=None):
        return get(self.ns, key, default)

    def set(self, key, value):
        set(self.ns, key, value)

    def delete(self, key):
        delete(self.ns, key)


def scope(ns):
    return Scope(ns)
