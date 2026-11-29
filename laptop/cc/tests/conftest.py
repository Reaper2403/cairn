import asyncio
import socket
import sys
import threading
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # laptop/
import os  # noqa: E402

os.environ["CAIRN_NO_APP"] = "1"

from cc import config  # noqa: E402

config.LLAMA_URL = "http://127.0.0.1:9"  # nothing listens: model calls fail fast → rule fallback


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


class Server:
    def __init__(self, tmp, enable_chdb=False, start_bg=True):
        import uvicorn

        from cc.app import create_app
        self.app = create_app(data_dir=tmp, enable_chdb=enable_chdb, use_model=True, start_bg=start_bg)
        self.hub = self.app.state.hub
        self.port = free_port()
        self.url = f"ws://127.0.0.1:{self.port}"
        self.http = f"http://127.0.0.1:{self.port}"
        self.srv = uvicorn.Server(uvicorn.Config(self.app, host="127.0.0.1", port=self.port, log_level="warning"))
        self.thread = threading.Thread(target=self.srv.run, daemon=True)
        self.thread.start()
        for _ in range(200):
            if self.srv.started:
                break
            time.sleep(0.05)

    def call(self, fn, *a):
        """Run fn on the server's event loop (thread-safe)."""
        return asyncio.run_coroutine_threadsafe(_wrap(fn, *a), self.hub.loop).result(10)

    def stop(self):
        self.srv.should_exit = True
        self.thread.join(5)


async def _wrap(fn, *a):
    r = fn(*a)
    if asyncio.iscoroutine(r):
        r = await r
    return r


@pytest.fixture
def server(tmp_path):
    s = Server(tmp_path)
    yield s
    s.stop()


@pytest.fixture
def server_chdb(tmp_path):
    s = Server(tmp_path, enable_chdb=True)
    yield s
    s.stop()


@pytest.fixture
def server_nobg(tmp_path):
    """No background loops: tests that drive a loop step themselves (no race with the 1 s tick)."""
    s = Server(tmp_path, start_bg=False)
    yield s
    s.stop()
