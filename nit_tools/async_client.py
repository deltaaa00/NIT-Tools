"""Async access to the synchronous client through a serialized worker thread."""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from functools import partial

from .client import NITClient


class _AsyncProxy:
    def __init__(self, owner, target):
        self._owner = owner
        self._target = target

    def __getattr__(self, name):
        if name.startswith('_'):
            raise AttributeError(name)
        value = getattr(self._target, name)
        if not callable(value):
            return value

        async def call(*args, **kwargs):
            return await self._owner._run(value, *args, **kwargs)
        return call


class AsyncNITClient:
    """Await client operations without blocking an application's event loop.

    Calls on one client run sequentially, including after caller cancellation.
    Use separate clients for independent accounts. Close with an async context
    manager or await aclose() to release the worker thread.
    """

    def __init__(self, token: str, school_id: str | int, user_id: str, **kwargs):
        self._initialize(NITClient(token, school_id, user_id, **kwargs))

    def _initialize(self, client):
        self._client = client
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix='nit-tools')
        self._closed = False

    @classmethod
    def from_auth(cls, auth, **kwargs):
        result = cls.__new__(cls)
        result._initialize(NITClient.from_auth(auth, **kwargs))
        return result

    @classmethod
    async def connect(cls, *args, **kwargs):
        result = cls.__new__(cls)
        # Run browser login in the same worker used by later reauthentication.
        result._initialize(None)
        try:
            result._client = await result._run(NITClient.connect, *args, **kwargs)
        except BaseException:
            await result.aclose()
            raise
        return result

    async def _run(self, function, *args, **kwargs):
        if self._closed:
            raise RuntimeError('AsyncNITClient is closed')
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(self._executor, partial(function, *args, **kwargs))

    def __getattr__(self, name):
        return getattr(_AsyncProxy(self, self._client), name)

    def my_class(self, class_id=None):
        """Return a class proxy whose methods can be awaited."""
        return _AsyncProxy(self, self._client.my_class(class_id))

    async def aclose(self):
        """Wait for pending work and release the serialized worker."""
        if not self._closed:
            self._closed = True
            await asyncio.to_thread(self._executor.shutdown, wait=True)

    async def __aenter__(self):
        if self._closed:
            raise RuntimeError('AsyncNITClient is closed')
        return self

    async def __aexit__(self, *exc):
        await self.aclose()
