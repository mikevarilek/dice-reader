"""Replay a local Windows camera recording through Capture at 10 observations/s.

Use a progressive, fixed-resolution, limited-range BT.709 clip. Media Foundation
decodes locally. A temporary NV12 file separates decoding from the timed pass.
At UHD this needs about 119 MiB per second. Keep the JSONL observations and the replay receipt together.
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


def sample(reader, target, offset, recorded=False, selected=None):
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
                if selected is not None and not any(ms + delta in selected for delta in (-2, -1, 0, 1, 2)):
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
                if not recorded:
                    step = max(step + 100, ms + 50)


def decode(path, target, offset, recorded=False, selected=None):
    check(ct.windll.ole32.CoInitializeEx(None, 0))
    try:
        check(ct.windll.mfplat.MFStartup(0x20070, 0))
        try:
            with interface() as reader:
                check(ct.windll.mfreadwrite.MFCreateSourceReaderFromURL(
                    ct.c_wchar_p(str(path)), None, ct.byref(reader)))
                sample(reader, target, offset, recorded, selected)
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


def measure(rows,events):
    results=[]
    last_end=-1
    for event in events:
        rest,end=event["rest_ms"],event["end_ms"]
        samples=[r for r in rows if rest<=r["presented"]<end]
        if not samples or rest<last_end:
            raise ValueError("Review event boundaries and replay coverage")
        last_end=end
        decisions=[r for r in samples if r["total"] is not None]
        first=decisions[0] if decisions else None
        def layout(row):
            return sorted((d["Sides"],d["Guess"],d["Accepted"]) for d in row["boxes"] or [])
        held=next((r for r in samples if r["status"] is not None),None)
        results.append(dict(event,first_total=first["total"] if first else None,
            held_ms=held["presented"]-rest if held else None,latency_ms=first["presented"]-rest if first else None,
            missed=not decisions and event["total"] is not None,
            wrong_frames=sum(r["total"]!=event["total"] for r in decisions),
            stale_frames=sum(r["selected"] is not None and r["selected"]<event.get("motion_ms",0) for r in decisions),
            changes=sum(a["status"] is not None and (a["status"]!=b["status"] or a["total"]!=b["total"] or layout(a)!=layout(b))
                        for a,b in zip(samples,samples[1:]))))
    return results


def comparison(baseline,candidate):
    if not baseline or len(baseline)!=len(candidate):
        raise ValueError("Missing paired motion intervals")
    results=[]
    for old,new in zip(baseline,candidate):
        if any(old[k]!=new[k] for k in ("rest_ms","end_ms","total")):
            raise ValueError("Replay event mismatch")
        def correct(r):
            return r["total"] is not None and r["first_total"]==r["total"] and not r["wrong_frames"]
        warnings=[]
        if correct(old) and not correct(new):
            warnings.append("lost correct total")
        for k in ("wrong_frames","changes","stale_frames"):
            if new[k]>old[k]:
                warnings.append("more "+k.replace("_"," "))
        latency=None
        if old["held_ms"] is not None and new["held_ms"] is not None:
            latency=round(new["held_ms"]-old["held_ms"],1)
        results.append(dict(rest_ms=new["rest_ms"],expected=new["total"],installed=old["first_total"],
                            candidate=new["first_total"],change_ms=latency,warnings=warnings))
    return results


def recording_info(folder, reader_samples=False):
    """Read framing and timing only. Machine guesses never become reviewed intervals."""
    with (folder / "events.jsonl").open(encoding="utf-8-sig") as source:
        start = json.loads(next(source, "null"))
        if not start or start.get("kind") != "start" or start.get("schema") != 1:
            raise ValueError("Missing recording header")
        tray = start["header"]["tray_xywh"]
        if tray is not None:
            if (not isinstance(tray, list) or len(tray) != 4 or any(type(n) is not int for n in tray)
                    or min(tray[:2]) < 0 or min(tray[2:]) < 1 or tray[0]+tray[2] > start["width"]
                    or tray[1]+tray[3] > start["height"]):
                raise ValueError("Invalid recording tray")
        times = []
        samples = []
        flags = []
        end = None
        for line in source:
            row = json.loads(line)
            if row["kind"] == "frame":
                times.append(row["ms"])
            elif row["kind"] == "sample":
                samples.append(row["image_ms"])
            elif row["kind"] == "flag":
                flags.append(row["ms"])
            end = row
        if not times or not end or end["kind"] != "end" or end["frames"] != len(times):
            raise ValueError("Recording timeline is incomplete")
    if reader_samples:
        if not samples or not set(samples).issubset(times) or samples != sorted(set(samples)):
            raise ValueError("Missing recorded reader exposures. Replay the full recording instead.")
        times = samples
    return tray, times, flags, end["dropped"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video", type=Path, help="Capture recording folder or a standalone video")
    parser.add_argument("output", type=Path, help="New .jsonl result file")
    parser.add_argument("--reader-samples", action="store_true", help="Replay only recorded exposures sampled by the live reader")
    parser.add_argument("--diagnostics", action="store_true", help="Write reader events next to the output in OUTPUT.diagnostics")
    parser.add_argument("--reference", action="store_true", help="Supply the first frame as an empty reference")
    parser.add_argument("--offset-ms", type=int, default=0, help="Start sampling this many milliseconds into the video")
    parser.add_argument("--locator",type=Path,help="Run the specified candidate locator")
    parser.add_argument("--runner",type=Path,default=RUNNER,help="Matching CaptureChecks executable")
    parser.add_argument("--compare-installed",action="store_true",help="Replay the same decoded recording on the installed build too")
    parser.add_argument("--events",type=Path,help="Reviewed JSON intervals with rest_ms, end_ms and total")
    parser.add_argument("--models",type=Path,default=MODELS,help="Packaged candidate model folder")
    args = parser.parse_args()
    if args.compare_installed and (not args.events or args.locator):
        parser.error("Use reviewed events and the complete packaged reader for a paired replay")
    import sys
    sys.path.insert(0, str(OUT.parent / "learning"))
    from model_files import digest, model_hashes
    baseline=args.output.with_suffix(".installed.jsonl")
    if args.compare_installed and baseline.exists():
        parser.error("Choose a new comparison path")
    if not args.runner.is_file() or not args.models.is_dir():
        parser.error("Build Capture with release/build_capture.py first")
    recorded = args.video.is_dir()
    tray_args = []
    if args.reader_samples and not recorded:
        parser.error("Choose a Capture recording folder for --reader-samples")
    if recorded:
        if args.offset_ms:
            parser.error("Use a video file for an alternate sampling phase")
        tray, times, flags, dropped = recording_info(args.video, args.reader_samples)
        if tray:
            tray_args = ["--tray", *map(str, tray)]
        print(f"Replaying {len(times)} frames, {dropped} dropped. F8 markers in ms {flags}. Tray {tray or 'full frame'}.")
        args.video = args.video / "roll.mp4"
    if args.offset_ms < 0 or args.output.exists() or not args.video.is_file():
        parser.error("Use a nonnegative offset, existing local recording and unused output path")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=args.output.parent) as tmp:
        raw = Path(tmp) / "frames.nv12"
        decode(args.video.resolve(), raw, args.offset_ms, recorded, set(times) if args.reader_samples else None)
        if recorded:
            with raw.open("rb") as stream:
                for expected in times:
                    head = stream.read(12)
                    if len(head) != 12:
                        raise ValueError("Recording ends before its timeline")
                    ms, width, height = struct.unpack("<iii", head)
                    if abs(ms - expected) > 2:
                        raise ValueError("Recording timestamps differ from the timeline")
                    stream.seek(width * height * 3 // 2, 1)
                if stream.tell() != raw.stat().st_size:
                    raise ValueError("Recording length differs from the timeline")
        if args.compare_installed:
            installed=model_hashes(MODELS)
            runner=digest(RUNNER)
            subprocess.run([RUNNER,"--video-replay",MODELS,raw,baseline,
                            "reference" if args.reference else "auto", *tray_args],check=True)
        extra = [args.locator] if args.locator else []
        action = "--video-replay-log" if args.diagnostics else "--video-replay"
        subprocess.run([args.runner, action, args.models, raw, args.output,
                        "reference" if args.reference else "auto", *extra, *tray_args], check=True)
    report(args.output)
    rows=[json.loads(line) for line in args.output.read_text().splitlines()]
    hashes=model_hashes(args.models)
    if args.locator:
        hashes["locator.onnx"]=digest(args.locator)
    record=dict(output=digest(args.output),frames=len(rows),models=hashes,runner=digest(args.runner),
                reference=args.reference,video=digest(args.video),offset_ms=args.offset_ms)
    if recorded:
        record.update(tray_xywh=tray, flags_ms=flags, dropped=dropped, reader_samples=args.reader_samples,
                      timeline=digest(args.video.parent / "events.jsonl"))
    if args.events:
        events=json.loads(args.events.read_text(encoding="utf8"))
        record.update(events=digest(args.events),rolls=measure(rows,events))
        print(json.dumps(record["rolls"],indent=2))
        if args.compare_installed:
            if installed!=model_hashes(MODELS) or runner!=digest(RUNNER):
                raise ValueError("Installed reader changed during replay")
            old=measure([json.loads(s) for s in baseline.read_text().splitlines()],events)
            changes=comparison(old,record["rolls"])
            record.update(baseline=dict(models=installed,runner=runner,output=digest(baseline),rolls=old),
                          comparison=changes)
            print(json.dumps(changes,indent=2))
    args.output.with_suffix(".replay.json").write_text(json.dumps(record,indent=2),encoding="utf8")


if __name__ == "__main__":
    main()
