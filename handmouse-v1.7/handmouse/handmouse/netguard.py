"""
Network guard: makes "fully local" something the program enforces rather
than just promises.

Calling install() wraps Python's socket entry points so that any connection
to a non-local address raises. Same-machine sockets (Unix sockets, loopback)
stay allowed: they never leave your computer, and some libraries need them
(pynput talks to the X display through one on Linux).

Nothing in GazeMouse needs the network once the face model has been
downloaded (which setup_model.py does *before* the app starts), so any
connection attempt after this point is a bug, and you get a loud error
instead of silent traffic.

Limitation, stated honestly: this covers code that goes through Python's
socket module (which is all the Python code here and in its dependencies).
Native C++ code inside a library could in principle open its own sockets.
MediaPipe's on-device inference does not, but if you want an OS-level
guarantee, the README shows a one-line Windows Firewall rule that blocks the
virtual environment's python from the network entirely.
"""
from __future__ import annotations

import ipaddress
import socket

_installed = False
_LOCAL_NAMES = {None, "", "localhost", "localhost.localdomain"}


class NetworkBlockedError(RuntimeError):
    pass


def _raise(target):
    raise NetworkBlockedError(
        f"GazeMouse runs fully offline: a network connection to {target!r} was blocked.")


def _is_local(host) -> bool:
    """Loopback and same-machine sockets are not 'the network'. Libraries
    use them for local plumbing (e.g. talking to the X display on Linux)."""
    if isinstance(host, bytes):
        host = host.decode(errors="ignore")
    if host in _LOCAL_NAMES:
        return True
    try:
        return ipaddress.ip_address(str(host).split("%")[0]).is_loopback
    except ValueError:
        return False


def install() -> None:
    global _installed
    if _installed:
        return
    orig_connect = socket.socket.connect
    orig_connect_ex = socket.socket.connect_ex
    orig_sendto = socket.socket.sendto
    orig_getaddrinfo = socket.getaddrinfo

    def _check(sock, address):
        if getattr(socket, "AF_UNIX", None) is not None and sock.family == socket.AF_UNIX:
            return
        host = address[0] if isinstance(address, tuple) else address
        if not _is_local(host):
            _raise(host)

    def connect(self, address):
        _check(self, address)
        return orig_connect(self, address)

    def connect_ex(self, address):
        _check(self, address)
        return orig_connect_ex(self, address)

    def sendto(self, data, *args):
        _check(self, args[-1])
        return orig_sendto(self, data, *args)

    def getaddrinfo(host, *args, **kwargs):
        if not _is_local(host):
            _raise(host)
        return orig_getaddrinfo(host, *args, **kwargs)

    socket.socket.connect = connect          # type: ignore[assignment]
    socket.socket.connect_ex = connect_ex    # type: ignore[assignment]
    socket.socket.sendto = sendto            # type: ignore[assignment]
    socket.getaddrinfo = getaddrinfo         # type: ignore[assignment]
    # create_connection and gethostbyname go through getaddrinfo/connect.
    socket.gethostbyname = lambda h: (_raise(h) if not _is_local(h) else "127.0.0.1")  # type: ignore
    _installed = True


def is_installed() -> bool:
    return _installed
