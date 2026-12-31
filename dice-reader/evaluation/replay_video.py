"""Replay a local Windows camera recording through Capture at 10 observations/s.

Use a progressive, fixed-resolution, limited-range BT.709 clip. Media Foundation
decodes locally. A temporary NV12 file separates decoding from the timed pass.
At UHD this needs about 119 MiB per second. Only the JSONL results are kept.
"""
import argparse
from contextlib import contextmanager
import ctypes as ct
import json
from pathlib import Path
import statistics
import struct
import subprocess
import tempfile
import uuid

OUT = Path(__file__).resolve().parents[1] / "out"
RUNNER = OUT / "evaluations/capture/CaptureChecks.exe"
MODELS = OUT / "capture/DiceReader"
PTR, UINT, LONG = ct.c_void_p, ct.c_uint32, ct.c_int64


def guid(value):
    return ct.cast((ct.c_byte * 16).from_buffer_copy(uuid.UUID(value).bytes_le), PTR)


def check(hr):
    if hr < 0:
        raise OSError(f"Media Foundation HRESULT 0x{hr & 0xffffffff:08X}")


def out(value):
    return ct.cast(ct.byref(value), PTR)


def invoke(obj, slot, *args):
    table = ct.cast(obj, ct.POINTER(ct.POINTER(PTR)))[0]
    call = ct.WINFUNCTYPE(ct.c_long, PTR, *(type(v) for v in args))(table[slot])
    hr = call(obj, *args)
    if slot != 2:  # IUnknown::Release returns the remaining reference count
        check(hr)


@contextmanager
def interface():
    ptr = PTR()
    try:
        yield ptr
    finally:
        if ptr.value:
            invoke(ptr, 2)


def sample(reader, target, offset):
    # IMFSourceReader::SetStreamSelection, SetCurrentMediaType and GetCurrentMediaType
    video = UINT(0xfffffffc)
    invoke(reader, 4, UINT(0xfffffffe), UINT(0))
    invoke(reader, 4, video, UINT(1))
    with interface() as media:
        check(ct.windll.mfplat.MFCreateMediaType(ct.byref(media)))
        # IMFAttributes::SetGUID for MF_MT_MAJOR_TYPE (video) and MF_MT_SUBTYPE (NV12)
        invoke(media, 24, guid("48eba18e-f8c9-4687-bf11-0a74c9f96a8f"),
               guid("73646976-0000-0010-8000-00aa00389b71"))
        invoke(media, 24, guid("f7e34c9a-42e8-4714-b74b-cb29d72c35e5"),
               guid("3231564e-0000-0010-8000-00aa00389b71"))
        invoke(reader, 7, video, PTR(), media)
    with interface() as media:
        invoke(reader, 6, video, out(media))
        dim = LONG()
        invoke(media, 8, guid("1652c33d-d6b2-4012-b834-72030849a37d"), out(dim))
        w, h = dim.value >> 32, dim.value & 0xffffffff
    if not (2 <= w <= 8192 and 2 <= h <= 8192 and w % 2 == h % 2 == 0):
        raise ValueError(f"Unsupported NV12 dimensions {w} x {h}")
    step = offset
    with target.open("xb") as stream:
        while True:
            flags, stamp = UINT(), LONG()
            with interface() as frame:
                # IMFSourceReader::ReadSample. Convert 100 ns units to milliseconds.
                invoke(reader, 9, video, UINT(), PTR(), out(flags), out(stamp), out(frame))
                # A decoder can announce its negotiated type on the first sample.
                if flags.value & 1 or (flags.value & 0x30 and stream.tell()):
                    raise ValueError("Decoder error or midstream format change")
                if flags.value & 2:
                    break
                ms = round(stamp.value / 10000)
                if not frame.value or ms < step - 10:
                    continue
                with interface() as buf:
                    invoke(frame, 41, out(buf))  # IMFSample::ConvertToContiguousBuffer
                    address, size = PTR(), UINT()
                    invoke(buf, 3, out(address), PTR(), out(size))  # IMFMediaBuffer::Lock
                    try:
                        if size.value != w*h*3//2:
                            raise ValueError("Expected tightly packed NV12 pixels")
                        stream.write(struct.pack("<iii", ms, w, h))
                        stream.write(ct.string_at(address, size.value))
                    finally:
                        invoke(buf, 4)
                step = max(step + 100, ms + 50)


def decode(path, target, offset):
    check(ct.windll.ole32.CoInitializeEx(None, 0))
    try:
        check(ct.windll.mfplat.MFStartup(0x20070, 0))
        try:
            with interface() as reader:
                check(ct.windll.mfreadwrite.MFCreateSourceReaderFromURL(
                    ct.c_wchar_p(str(path)), None, ct.byref(reader)))
                sample(reader, target, offset)
        finally:
            check(ct.windll.mfplat.MFShutdown())
    finally:
        ct.windll.ole32.CoUninitialize()


def report(path):
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    last = None
    for row in rows:
        if row["status"] != last:
            labels = " ".join(f"d{r['Sides']}={r['Guess']}" if r["Accepted"] else "?"
                              for r in row["boxes"] or [])
            print(f"{row['presented']/1000:7.3f}s  {row['status'] or 'Released'}  {labels}")
            last = row["status"]
    times = [c["ms"] for row in rows for c in row["calls"]]
    print(f"{len(rows)} frames, {len(times)} predictions. Peak replay lag {max(r['lag'] for r in rows):.1f} ms.")
    if times:
        print(f"Median model time per box {statistics.median(times):.1f} ms.")
    print(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video", type=Path)
    parser.add_argument("output", type=Path, help="New .jsonl result file")
    parser.add_argument("--reference", action="store_true", help="Supply the first frame as an empty reference")
    parser.add_argument("--offset-ms", type=int, default=0, help="Start sampling this many milliseconds into the video")
    parser.add_argument("--locator",type=Path,help="Run the specified candidate locator")
    parser.add_argument("--runner",type=Path,default=RUNNER,help="Matching CaptureChecks executable")
    args = parser.parse_args()
    if not args.runner.is_file() or not MODELS.is_dir():
        parser.error("Build Capture with release/build_capture.py first")
    if args.offset_ms < 0 or args.output.exists() or not args.video.is_file():
        parser.error("Use a nonnegative offset, existing local recording and unused output path")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=args.output.parent) as tmp:
        raw = Path(tmp) / "frames.nv12"
        decode(args.video.resolve(), raw, args.offset_ms)
        extra = [args.locator] if args.locator else []
        subprocess.run([args.runner, "--video-replay", MODELS, raw, args.output,
                        "reference" if args.reference else "auto", *extra], check=True)
    report(args.output)


if __name__ == "__main__":
    main()
