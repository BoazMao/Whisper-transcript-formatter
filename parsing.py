import re
from pathlib import Path
from dataclasses import dataclass
from typing import List


TIME_LINE_RE = re.compile(
    r'^\[(\d{2}):(\d{2}):(\d{2})\.\d{3}\s*-->\s*(\d{2}):(\d{2}):(\d{2})\.\d{3}\]\s*(.*)$'
)


@dataclass
class Cue:
    start_sec: int
    end_sec: int
    text: str


@dataclass
class Paragraph:
    speaker: str
    start_sec: int
    text: str


def hms_to_seconds(h: str, m: str, s: str) -> int:
    return int(h) * 3600 + int(m) * 60 + int(s)


def format_timestamp(total_seconds: int) -> str:
    minutes = total_seconds // 60
    seconds = total_seconds % 60
    return f"{minutes}:{seconds:02d}"


def normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip())


def parse_cues(raw_text: str) -> List[Cue]:
    cues: List[Cue] = []

    for line in raw_text.splitlines():
        line = line.strip()
        if not line:
            continue

        match = TIME_LINE_RE.match(line)
        if not match:
            continue

        sh, sm, ss, eh, em, es, text = match.groups()

        cues.append(
            Cue(
                start_sec=hms_to_seconds(sh, sm, ss),
                end_sec=hms_to_seconds(eh, em, es),
                text=normalize_text(text),
            )
        )

    return cues


def should_start_new_paragraph(current_text: str, prev_end: int, next_start: int) -> bool:
    pause_threshold_seconds = 3

    if next_start - prev_end > pause_threshold_seconds:
        return True

    if current_text.endswith((".", "?", "!", '"')):
        return True

    return False


SENTENCE_SPLIT_RE = re.compile(r'(?<=[.!?])\s+')


def split_into_sentences(text: str) -> List[str]:
    return SENTENCE_SPLIT_RE.split(text.strip())


def group_into_paragraphs(cues: List[Cue], speaker: str = "Speaker", sentences_per_paragraph: int = 5) -> List[Paragraph]:
    paragraphs: List[Paragraph] = []

    if not cues:
        return paragraphs

    current_start = cues[0].start_sec
    sentence_buffer: List[str] = []

    for cue in cues:
        sentences = split_into_sentences(cue.text)

        for sentence in sentences:
            if not sentence:
                continue

            sentence_buffer.append(sentence.strip())

            if len(sentence_buffer) == sentences_per_paragraph:
                paragraphs.append(
                    Paragraph(
                        speaker=speaker,
                        start_sec=current_start,
                        text=" ".join(sentence_buffer),
                    )
                )
                sentence_buffer = []
                current_start = cue.start_sec

    # leftover sentences
    if sentence_buffer:
        paragraphs.append(
            Paragraph(
                speaker=speaker,
                start_sec=current_start,
                text=" ".join(sentence_buffer),
            )
        )

    return paragraphs


def format_transcript(raw_text: str, speaker: str = "Speaker") -> str:
    cues = parse_cues(raw_text)
    paragraphs = group_into_paragraphs(cues, speaker=speaker)

    return "\n\n".join(
        f"{p.speaker}: ({format_timestamp(p.start_sec)}) {p.text}"
        for p in paragraphs
    )


def process_file(input_path: str, output_path: str, speaker: str = "Speaker") -> None:
    raw_text = Path(input_path).read_text(encoding="utf-8")
    formatted = format_transcript(raw_text, speaker=speaker)
    Path(output_path).write_text(formatted, encoding="utf-8")


if __name__ == "__main__":
    process_file(
        input_path="Pasted text.txt",
        output_path="formatted_transcript.txt",
        speaker="Speaker",
    )