"""Repeated Waitress start/stop regression test for the Android server lifecycle."""
import gc
import http.client
import os
import socket
import threading
import warnings

from waitress import create_server, wasyncore


def app(environ, start_response):
    body = b"ok"
    start_response("200 OK", [("Content-Length", str(len(body)))])
    return [body]


def fd_count():
    try:
        return len(os.listdir("/proc/self/fd"))
    except OSError:
        return None


def stop(server, thread):
    if thread.is_alive():
        try:
            server.trigger.pull_trigger(
                lambda: wasyncore.close_all(server._map, ignore_all=True)
            )
        except Exception:
            pass
    thread.join(timeout=7)
    try:
        server.close()
    except Exception:
        pass
    try:
        wasyncore.close_all(getattr(server, "_map", None), ignore_all=True)
    except Exception:
        pass
    server.task_dispatcher.shutdown(cancel_pending=True, timeout=5)
    if thread.is_alive():
        raise AssertionError("Waitress I/O thread did not stop")


def main():
    baseline = fd_count()
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always", ResourceWarning)
        for cycle in range(12):
            listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            listener.bind(("127.0.0.1", 0))
            listener.listen(128)
            try:
                server = create_server(app, sockets=[listener], threads=2)
            except BaseException:
                listener.close()
                raise
            thread = threading.Thread(target=server.run, name=f"waitress-test-{cycle}")
            thread.start()
            try:
                connection = http.client.HTTPConnection(
                    "127.0.0.1", int(server.effective_port), timeout=3
                )
                try:
                    connection.request("GET", "/")
                    response = connection.getresponse()
                    assert response.status == 200
                    assert response.read() == b"ok"
                finally:
                    connection.close()
            finally:
                stop(server, thread)
            gc.collect()
            assert not server._map, f"Waitress socket map not empty in cycle {cycle}"
            current = fd_count()
            if baseline is not None and current is not None:
                assert current <= baseline + 1, (
                    f"FD count grew in cycle {cycle}: baseline={baseline}, current={current}"
                )

        leaked = [str(item.message) for item in caught
                  if issubclass(item.category, ResourceWarning)]
        assert not leaked, "ResourceWarning during server lifecycle: " + "; ".join(leaked)
    print("[PASS] 12 Waitress start/stop cycles: no ResourceWarning or FD growth.")


if __name__ == "__main__":
    main()
