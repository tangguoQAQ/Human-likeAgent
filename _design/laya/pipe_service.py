"""Single-client, local Windows pipe for the Laya V3 worker."""
import json
import logging
from pathlib import Path
import sys

from laya_client import LayaClient


def reject_constant(value):
    raise ValueError("non-standard JSON number")


def load_config(path):
    cfg = json.loads(path.read_text("utf-8-sig"), parse_constant=reject_constant)
    if not isinstance(cfg, dict):
        raise ValueError("expected a JSON object")
    root = cfg.get("layaRoot")
    if not isinstance(root, str) or not root.strip():
        raise ValueError("layaRoot must point to the model directory")
    root = (path.parent / root).resolve()
    for name in (".gpu/Scripts/python.exe", "route_v3.py"):
        if not (root / name).is_file():
            raise ValueError(f"layaRoot missing {name}")
    name = cfg.get("pipeName", "hla-local-decision-model")
    if (not isinstance(name, str) or not name.strip() or len(name) > 247
            or any(ch in name for ch in ("/", "\\", "\0"))):
        raise ValueError("invalid pipeName")
    timeouts = []
    for field, default in (("modelStartupTimeoutMs", 120000), ("modelRequestTimeoutMs", 10000)):
        value = cfg.get(field, default)
        if type(value) is not int or not 0 < value <= 2147483647:
            raise ValueError(f"invalid {field}")
        timeouts.append(value / 1000)
    return root, r"\\.\pipe" + "\\" + name, timeouts


def request(line):
    obj = json.loads(line.decode("utf8"), parse_constant=reject_constant)
    if not isinstance(obj, dict):
        raise ValueError("expected an object")
    text, context = obj.get("text"), obj.get("context", "")
    if not isinstance(text, str) or not text.strip() or not isinstance(context, str):
        raise ValueError("expected nonempty text and optional string context")
    # Escaped lone surrogates cannot be passed to the UTF-8 worker.
    text.encode("utf8")
    context.encode("utf8")
    return text, context


def session(handle, client, file):
    pending = bytearray()
    while True:
        _, chunk = file.ReadFile(handle, 65536)
        if not chunk:
            return
        pending.extend(chunk)
        while b"\n" in pending:
            end = pending.index(10)
            try:
                text, context = request(pending[:end])
            except (ValueError, RecursionError):
                logging.warning("Invalid request, closing connection")
                return
            del pending[:end + 1]
            result = client.route(text, context)
            payload = json.dumps(result, ensure_ascii=False, allow_nan=False)
            file.WriteFile(handle, (payload + "\n").encode("utf8"))


def serve(name, client):
    import pywintypes
    import win32file
    import win32pipe as pipe

    while True:
        handle = pipe.CreateNamedPipe(
            name, pipe.PIPE_ACCESS_DUPLEX,
            pipe.PIPE_TYPE_BYTE | pipe.PIPE_READMODE_BYTE | pipe.PIPE_WAIT | 0x8,
            1, 65536, 65536, 0, None)  # PIPE_REJECT_REMOTE_CLIENTS
        try:
            try:
                pipe.ConnectNamedPipe(handle, None)
            except pywintypes.error as exc:
                if exc.winerror != 535:  # ERROR_PIPE_CONNECTED
                    raise
            session(handle, client, win32file)
        except pywintypes.error as exc:
            if exc.winerror not in (109, 232, 233):  # broken/closing/disconnected
                raise
        finally:
            handle.Close()


def main():
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).with_name("pipe.local.json")
    root, name, timeouts = load_config(path.resolve())
    try:
        import win32pipe, win32file, pywintypes
    except ImportError as exc:
        raise RuntimeError("Install pywin32 in the service environment") from exc
    with LayaClient(root, *timeouts) as client:
        serve(name, client)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
    except Exception:
        logging.exception("Laya pipe service failed")
        sys.exit(1)
