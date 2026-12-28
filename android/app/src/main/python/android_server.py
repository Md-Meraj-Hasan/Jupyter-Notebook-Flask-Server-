"""Lifecycle-managed local Waitress server for the Android notebook."""
import os
import socket
import threading
from pathlib import Path

from waitress import create_server, wasyncore
from jupyter import app

PROJECT_DIR = Path(__file__).resolve().parent
os.chdir(str(PROJECT_DIR))

_server_lock = threading.RLock()
_server = None
_server_thread = None


def _close_server_resources(server):
    """Close every Waitress channel, trigger FD, listener and worker thread."""
    if server is None:
        return
    try:
        # BaseWSGIServer.close() closes the trigger and listening socket, but
        # does not close accepted channels or stop its task dispatcher.
        server.close()
    except Exception:
        pass
    try:
        # This also closes the POSIX wasyncore.file_wrapper duplicated pipe FD
        # owned by Waitress' trigger, plus any accepted client sockets.
        wasyncore.close_all(getattr(server, "_map", None), ignore_all=True)
    except Exception:
        pass
    dispatcher = getattr(server, "task_dispatcher", None)
    if dispatcher is not None:
        try:
            dispatcher.shutdown(cancel_pending=True, timeout=5)
        except Exception:
            pass


def start_server():
    """Run the single local server; always release its resources on exit."""
    global _server, _server_thread
    with _server_lock:
        if _server is not None:
            return
        # Bind before creating Waitress' trigger/file_wrapper. If the port is
        # already occupied, this fails with only this socket to close; older
        # Waitress startup paths could leak the trigger FD and unbound socket
        # when binding failed part-way through create_server().
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            listener.bind(("127.0.0.1", 8000))
            listener.listen(128)
            server = create_server(app, sockets=[listener], threads=4)
        except BaseException:
            listener.close()
            raise
        _server = server
        _server_thread = threading.current_thread()

    try:
        server.run()
    finally:
        _close_server_resources(server)
        with _server_lock:
            if _server is server:
                _server = None
                _server_thread = None


def stop_server():
    """Wake and stop the server loop, then wait briefly for full cleanup."""
    with _server_lock:
        server = _server
        server_thread = _server_thread

    if server is None:
        return

    try:
        # Execute close_all inside the Waitress I/O loop. This wakes select()
        # through the trigger and avoids racing a cross-thread close against
        # select() while it is monitoring the server's descriptors.
        server.trigger.pull_trigger(
            lambda: wasyncore.close_all(server._map, ignore_all=True)
        )
    except Exception:
        _close_server_resources(server)

    if server_thread is not None and server_thread is not threading.current_thread():
        server_thread.join(timeout=7)
