"""Run against a separately started pipe service. No model or process management."""
from contextlib import contextmanager
import json
import sys
import time
import unittest

import pywintypes
import win32file


NAME = r"\\.\pipe" + "\\" + (sys.argv.pop(1) if len(sys.argv) > 1 else "hla-local-decision-model")


@contextmanager
def connect():
    for _ in range(100):
        try:
            handle = win32file.CreateFile(NAME, win32file.GENERIC_READ | win32file.GENERIC_WRITE,
                                        0, None, win32file.OPEN_EXISTING, 0, None)
            break
        except pywintypes.error as exc:
            if exc.winerror not in (2, 231):
                raise
            time.sleep(0.01)
    else:
        raise TimeoutError(NAME)
    try:
        yield handle
    finally:
        handle.Close()


class Transport(unittest.TestCase):
    def test_invalid_then_reconnect(self):
        for bad in (b'\n', b'bad\n', b'{}\n', b'{"text":" "}\n',
                    b'{"text":"a","context":42}\n', b'\xff\n'):
            with connect() as handle:
                win32file.WriteFile(handle, bad)
                with self.assertRaises(pywintypes.error) as caught:
                    win32file.ReadFile(handle, 1024)
                self.assertIn(caught.exception.winerror, (109, 232, 233))
        self.check_pair()

    def check_pair(self):
        with connect() as handle:
            data = '{"text":"用快循环回答你好"}\n{"text":"调用慢循环"}\n'.encode()
            win32file.WriteFile(handle, data[:10])
            time.sleep(0.02)
            win32file.WriteFile(handle, data[10:])
            buf = b""
            while buf.count(b"\n") < 2:
                buf += win32file.ReadFile(handle, 1024)[1]
            self.assertEqual([json.loads(line)["invoke_slow"] for line in buf.splitlines()],
                             [False, True])

    def test_disconnect_before_response(self):
        with connect() as handle:
            win32file.WriteFile(handle, b'{"text":"hello"}\n')
        self.check_pair()


if __name__ == "__main__":
    unittest.main()
