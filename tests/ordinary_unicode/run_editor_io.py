#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Compile an extracted real editor I/O adapter and check ordinary UTF-8 round trips."""
import argparse
from pathlib import Path
import subprocess
import tempfile


def cases():
    return ("Hello, world!\n", "Привет, мир! Ёж\n", "ASCII и кириллица\nВторая строка\n")


def run(cc="cc"):
    source = Path(__file__).with_name("editor-io.c")
    with tempfile.TemporaryDirectory(prefix="mc-editor-ordinary-") as temp:
        root = Path(temp)
        exe = root / "editor-io"
        subprocess.run([cc, "-std=c11", "-D_POSIX_C_SOURCE=200809L", "-O2", str(source), "-o", str(exe)], check=True)
        count = 0
        for text in cases():
            data = text.encode("utf-8")
            for mode in ("block", "stream"):
                fixture = root / "input"
                output = root / "output"
                fixture.write_bytes(data)
                p = subprocess.run([str(exe), str(fixture), str(output), mode, "noop"],
                                   capture_output=True, timeout=10)
                if p.returncode != 0 or not output.is_file() or output.read_bytes() != data:
                    raise RuntimeError(f"round trip failed: {mode}, exit={p.returncode}")
                count += 1
        # Ordinary byte-preservation controls for malformed or truncated UTF-8.
        for data in (b"A\xffB\n", "Привет ".encode("utf-8") + b"\xd0"):
            for mode in ("block", "stream"):
                fixture, output = root / "input", root / "output"
                fixture.write_bytes(data)
                p = subprocess.run([str(exe), str(fixture), str(output), mode, "noop"],
                                   capture_output=True, timeout=10)
                if p.returncode != 0 or not output.is_file() or output.read_bytes() != data:
                    raise RuntimeError(f"byte preservation failed: {mode}")
                count += 1
        utf16 = root / "editor-utf16"
        subprocess.run([cc, "-std=c11", "-D_POSIX_C_SOURCE=200809L", "-O2",
                        str(source.with_name("editor-utf16.c")), "-o", str(utf16)], check=True)
        for encoding, endian in (("utf-16-le", "l"), ("utf-16-be", "b")):
            data = "Привет, мир! Ёж\n".encode(encoding)
            for read_mode in ("block", "stream"):
                for write_mode in ("stream", "block", "full"):
                    fixture, output = root / "input16", root / "output16"
                    fixture.write_bytes(data)
                    p = subprocess.run([str(utf16), str(fixture), str(output), endian,
                                        read_mode, write_mode], capture_output=True, timeout=10)
                    if p.returncode != 0 or not output.is_file() or output.read_bytes() != data:
                        raise RuntimeError(f"UTF-16 round trip failed: {encoding}/{read_mode}/{write_mode}")
                    count += 1
        return count


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cc", default="cc")
    args = parser.parse_args()
    print(f"ordinary editor I/O: {run(args.cc)} cases passed")


if __name__ == "__main__":
    main()
