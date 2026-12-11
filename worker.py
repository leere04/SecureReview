"""One private worker per request. Input PDF is opened only after limits apply."""
import base64
import ctypes
import errno
import io
import json
import resource
import sys
from types import SimpleNamespace


def deny_linux_network():
    lib = ctypes.CDLL("libseccomp.so.2")
    ptr = ctypes.c_void_p
    lib.seccomp_init.argtypes = [ctypes.c_uint32]
    lib.seccomp_init.restype = ptr
    lib.seccomp_syscall_resolve_name.argtypes = [ctypes.c_char_p]
    lib.seccomp_rule_add.argtypes = [ptr, ctypes.c_uint32, ctypes.c_int, ctypes.c_uint]
    lib.seccomp_load.argtypes = [ptr]
    lib.seccomp_release.argtypes = [ptr]
    ctx = lib.seccomp_init(0x7fff0000)
    if not ctx:
        raise RuntimeError("seccomp initialization failed")
    try:
        for name in (b"socket", b"socketpair", b"socketcall", b"io_uring_setup"):
            number = lib.seccomp_syscall_resolve_name(name)
            if number >= 0 and lib.seccomp_rule_add(ctx, 0x50000 | errno.EPERM, number, 0):
                raise RuntimeError("seccomp rule failed")
        if lib.seccomp_load(ctx):
            raise RuntimeError("seccomp load failed")
    finally:
        lib.seccomp_release(ctx)


def main():
    resource.setrlimit(resource.RLIMIT_CPU, (75, 80))
    resource.setrlimit(resource.RLIMIT_FSIZE, (64 << 20, 64 << 20))
    if sys.platform.startswith("linux"):
        deny_linux_network()
    import socket
    try:
        probe = socket.socket()
    except PermissionError:
        pass
    else:
        # macOS may permit socket creation but deny the connect operation.
        try:
            probe.connect(("127.0.0.1", 1))
        except PermissionError:
            pass
        else:
            raise RuntimeError("network restriction unavailable")
        finally:
            probe.close()
    from fastapi import HTTPException
    from fastapi.responses import Response
    from review_engine import approve, upload, viewing_copy
    req = json.load(sys.stdin)
    raw = base64.b64decode(req["raw"], validate=True)
    file = SimpleNamespace(file=io.BytesIO(raw))
    try:
        if req["op"] == "view":
            result = viewing_copy(raw, req["document"])
        elif req["op"] == "approve":
            result = approve(file, req["document"], req["decisions"], req["output"])
        else:
            result = upload(file)
        if isinstance(result, Response):
            result = {"pdf": base64.b64encode(result.body).decode("ascii")}
        reply = {"result": result}
    except HTTPException as exc:
        reply = {"status": exc.status_code, "detail": exc.detail}
    json.dump(reply, sys.stdout, ensure_ascii=False)


if __name__ == "__main__":
    main()
