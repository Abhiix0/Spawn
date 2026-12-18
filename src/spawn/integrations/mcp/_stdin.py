"""Cancellable stdin for the MCP SDK's explicit-stream stdio transport."""

import asyncio
from contextlib import contextmanager
from queue import SimpleQueue
import sys
from threading import Thread

from anyio import AsyncFile


class _Stdin(AsyncFile[str]):
    def __init__(self) -> None:
        # Own a separate reader so a read waiting during process shutdown
        # never holds a lock on Python's standard stream wrapper.
        super().__init__(
            open(sys.stdin.fileno(), encoding="utf-8", errors="replace", closefd=False)
        )
        self._loop = asyncio.get_running_loop()
        self._requests: SimpleQueue[asyncio.Future[str] | None] = SimpleQueue()
        self._reader = Thread(target=self._read, name="Spawnio stdin", daemon=True)
        self._reader.start()

    async def readline(self) -> str:
        request = self._loop.create_future()
        self._requests.put(request)
        return await request

    def _read(self) -> None:
        with self.wrapped as stream:
            while (request := self._requests.get()) is not None:
                try:
                    line = stream.readline()
                except OSError:
                    line = ""
                try:
                    self._loop.call_soon_threadsafe(self._deliver, request, line)
                except RuntimeError:
                    return
                if not line:
                    return

    @staticmethod
    def _deliver(request: asyncio.Future[str], line: str) -> None:
        if not request.done():
            request.set_result(line)

    def stop(self) -> None:
        self._requests.put(None)


@contextmanager
def cancellable_stdin():
    stream = _Stdin()
    try:
        yield stream
    finally:
        # A host may still hold its pipe open after SIGINT. The daemon
        # owns only stdin; the OS closes it when the CLI process exits.
        stream.stop()
