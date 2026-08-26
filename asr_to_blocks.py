#!/usr/bin/env python3
"""Convert timestamped ASR text into large, copy-ready transcript blocks."""

import argparse
import re
from dataclasses import dataclass
from pathlib import Path


TIMESTAMP = r"\d{1,2}:\d{2}:\d{2}(?:[.,]\d+)?"
ASR_LINE = re.compile(
    rf"^\s*\[?(?P<start>{TIMESTAMP})\s*-->\s*(?P<end>{TIMESTAMP})\]?\s*(?P<text>.*)$"
)
EVENTS = {
    "music": "Music",
    "singing": "Singing",
    "applause": "Applause",
    "laughter": "Laughter",
    "inaudible": "Inaudible",
    "unintelligible": "Unintelligible",
}


@dataclass
class Segment:
    start: float
    end: float
    text: str


def seconds(timestamp):
    hours, minutes, secs = timestamp.replace(",", ".").split(":")
    return int(hours) * 3600 + int(minutes) * 60 + float(secs)


def short_time(value):
    value = int(value)
    hours, remainder = divmod(value, 3600)
    minutes, secs = divmod(remainder, 60)
    return f"{hours}:{minutes:02d}:{secs:02d}" if hours else f"{minutes}:{secs:02d}"


def clean(text):
    text = re.sub(r"\s+", " ", text).strip()
    return re.sub(r"\s+([,.;:!?])", r"\1", text)


def normalize_event(text):
    match = re.fullmatch(r"\[([^]]+)]", text.strip())
    if not match:
        return None
    name = EVENTS.get(match.group(1).lower())
    return f"[{name}]" if name else None


def read_asr(path):
    """Read Whisper-style TXT or SRT/VTT into timestamped segments."""
    segments = []
    pending = None

    for raw_line in path.read_text(encoding="utf-8-sig").splitlines():
        line = raw_line.strip()
        if not line or line.isdigit():
            continue

        match = ASR_LINE.match(line)
        if match:
            start, end = seconds(match["start"]), seconds(match["end"])
            text = clean(match["text"])
            if text:
                segments.append(Segment(start, end, text))
                pending = None
            else:
                pending = (start, end)
            continue

        if pending:
            segments.append(Segment(*pending, clean(line)))
            pending = None
        elif segments:
            segments[-1].text = clean(f"{segments[-1].text} {line}")

    if not segments:
        raise ValueError("No timestamped ASR segments found")
    return segments


def make_blocks(segments, target_size=1600, max_size=2000, gap_seconds=15):
    """Group adjacent segments without changing their text or timestamps."""
    blocks = []
    parts = []
    block_start = previous_end = None

    def flush():
        nonlocal parts, block_start, previous_end
        if parts:
            blocks.append((block_start, clean(" ".join(parts))))
        parts, block_start, previous_end = [], None, None

    for segment in segments:
        event = normalize_event(segment.text)
        if event:
            flush()
            blocks.append((segment.start, event))
            continue

        candidate = clean(" ".join(parts + [segment.text]))
        has_large_gap = previous_end is not None and segment.start - previous_end >= gap_seconds
        if parts and (len(candidate) > max_size or has_large_gap):
            flush()

        if block_start is None:
            block_start = segment.start
        parts.append(segment.text)
        previous_end = segment.end

        text = clean(" ".join(parts))
        if len(text) >= target_size and re.search(r"[.!?][\"'”’)]?$", segment.text):
            flush()

    flush()
    return blocks


def render(blocks, label="Speaker"):
    return "\n\n".join(
        f"{label} ({short_time(start)}): {text}" for start, text in blocks
    ) + "\n"


def main():
    parser = argparse.ArgumentParser(description="Convert raw ASR into labeled text blocks")
    parser.add_argument("input", type=Path)
    parser.add_argument("-o", "--output", type=Path)
    parser.add_argument("--label", default="Speaker")
    parser.add_argument("--target-size", type=int, default=1600)
    parser.add_argument("--max-size", type=int, default=2000)
    parser.add_argument("--gap-seconds", type=float, default=15)
    args = parser.parse_args()

    if not 0 < args.target_size <= args.max_size:
        parser.error("block sizes must satisfy 0 < target-size <= max-size")

    output = args.output or args.input.with_name(f"{args.input.stem}-blocks.txt")
    segments = read_asr(args.input)
    blocks = make_blocks(segments, args.target_size, args.max_size, args.gap_seconds)
    output.write_text(render(blocks, args.label), encoding="utf-8")
    print(f"Created {len(blocks)} blocks: {output}")


if __name__ == "__main__":
    main()
