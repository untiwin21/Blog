"""Local lecture analysis and review-driven MP4 export."""

import argparse
import json
import math
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory


CHECKS = {
    "concepts": "개념·정의 정확성",
    "equations": "수식·유도",
    "logic": "논리 모순",
    "assumptions": "누락 개념·전제",
    "sequence": "내용 순서",
    "depth": "깊이·난이도",
    "repetition": "중복",
    "elaboration": "부연 설명",
    "examples": "예시·응용",
    "diction": "발음·발성",
    "pace": "속도",
    "fillers": "추임새·반복 표현",
    "dynamics": "높낮이·강약",
    "pdf_alignment": "PDF와 실제 설명 일치",
}


def run(*command, timeout=240):
    return subprocess.run(command, check=True, capture_output=True, text=True, timeout=timeout).stdout


def probe(video):
    data = json.loads(run("ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(video)))
    duration = float(data["format"]["duration"])
    kinds = {stream["codec_type"] for stream in data["streams"]}
    if not 0 < duration <= 3600 or not {"audio", "video"} <= kinds:
        raise ValueError("Provide a recording of at most 60 minutes with audio and video.")
    return duration


def write_json(path, value):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)


def segment_rows(rows, duration):
    if not isinstance(rows, list):
        raise ValueError("Captions must be an array.")
    output = []
    last_end = 0
    for row in rows:
        start, end = float(row["start"]), float(row["end"])
        phrase = row["text"].strip()
        if not last_end <= start < end <= duration + .03 or not phrase or len(phrase) > 1000:
            raise ValueError("Caption timestamps or text are invalid.")
        output.append({"start": start, "end": min(end, duration), "text": phrase})
        last_end = end
    return output


def transcribe(video, model_name, glossary, language="ko"):
    from faster_whisper import WhisperModel
    model = WhisperModel(model_name, device="cpu", compute_type="int8", local_files_only=True)
    segments, _ = model.transcribe(str(video), language=language, word_timestamps=True,
                                   initial_prompt=glossary[:1000] or None)
    return [{"start": segment.start, "end": segment.end, "text": segment.text}
            for segment in segments if segment.text.strip()]


def matching_pages(text, pages):
    tokens = {word for word in re.findall(r"\w{3,}", text.casefold())}
    if not tokens:
        return []
    ranked = sorted(((len(tokens & page_words), index + 1)
                     for index, page_words in enumerate(pages)), reverse=True)
    return [page for count, page in ranked[:3] if count >= 2]


def silence_candidates(video, duration):
    result = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(video), "-af",
                             "silencedetect=noise=-45dB:d=0.8", "-vn", "-f", "null", "-"],
                            check=True, capture_output=True, text=True, timeout=420)
    candidates = []
    start = None
    for line in result.stderr.splitlines():
        found_start = re.search(r"silence_start: ([-\d.]+)", line)
        found_end = re.search(r"silence_end: ([-\d.]+)", line)
        if found_start:
            start = max(0, float(found_start[1]))
        if found_end and start is not None:
            end = min(duration, float(found_end[1]))
            if end > start:
                candidates.append({"start": start, "end": end, "approved": False})
            start = None
    return candidates


def analyze(args):
    duration = probe(args.video)
    glossary = args.glossary.read_text(encoding="utf-8") if args.glossary else ""
    raw = json.loads(args.transcript.read_text(encoding="utf-8")) if args.transcript else transcribe(args.video, args.model, glossary)
    captions = segment_rows(raw, duration)
    pdf_text = run("pdftotext", "-layout", str(args.pdf), "-")
    pages = [page for page in pdf_text.split("\f") if page.strip()]
    vocabulary = [set(re.findall(r"\w{3,}", page.casefold())) for page in pages]
    attributed = [{**row, "candidate_pages": matching_pages(row["text"], vocabulary)} for row in captions]
    speech_time = sum(row["end"] - row["start"] for row in captions)
    eojeol = sum(len(row["text"].split()) for row in captions)
    fillers = []
    for row in captions:
        words = re.findall(r"(?<!\w)(?:음|어|그니까|그러니까)(?!\w)", row["text"])
        if words:
            fillers.append({"start": row["start"], "text": row["text"], "candidates": words})
    args.out.mkdir(parents=True, exist_ok=False)
    write_json(args.out / "transcript.json", attributed)
    write_json(args.out / "report.json", {
        "duration_seconds": duration,
        "pdf_pages_with_text": len(pages),
        "checks": {key: {"label": label, "status": "review_required"} for key, label in CHECKS.items()},
        "observations": {
            "captioned_seconds": round(speech_time, 1),
            "eojeol_per_captioned_minute": round(60 * eojeol / speech_time, 1) if speech_time else None,
            "filler_candidates": fillers,
        },
        "limits": ["후보 페이지는 단어 겹침으로 추정하며 실제 화면과 대조해야 합니다.",
                   "STT 결과와 관찰 지표만으로 기술적 오류, 발음 또는 강의 품질을 판정하지 않습니다."],
    })
    write_json(args.out / "edit-plan.json", {
        "title": args.video.stem, "description": "", "captions": captions,
        "english_captions": [], "silence_candidates": silence_candidates(args.video, duration),
        "approved_cuts": [], "chapters": [],
    })


def timestamp(seconds, separator=","):
    milliseconds = round(seconds * 1000)
    hours, rest = divmod(milliseconds, 3_600_000)
    minutes, rest = divmod(rest, 60_000)
    whole, fraction = divmod(rest, 1000)
    return f"{hours:02d}:{minutes:02d}:{whole:02d}{separator}{fraction:03d}"


def srt(rows):
    return "\n".join(f"{index}\n{timestamp(row['start'])} --> {timestamp(row['end'])}\n{row['text']}\n"
                     for index, row in enumerate(rows, 1))


def keep_intervals(cuts, duration):
    kept = []
    cursor = 0
    for row in cuts:
        start, end = float(row["start"]), float(row["end"])
        if row.get("approved") is not True or not cursor <= start < end <= duration:
            raise ValueError("Approved cuts must be ordered, disjoint and within the recording.")
        if start > cursor:
            kept.append((cursor, start))
        cursor = end
    if cursor < duration:
        kept.append((cursor, duration))
    if not kept or any(end - start < .08 for start, end in kept):
        raise ValueError("Cuts leave no usable content or an extremely short fragment.")
    return kept


def align(rows, kept):
    shifted = []
    offset = 0
    for start, end in kept:
        for row in rows:
            left, right = max(start, row["start"]), min(end, row["end"])
            if right - left >= .08:
                shifted.append({**row, "start": offset + left - start, "end": offset + right - start})
        offset += end - start
    return shifted


def render(args):
    duration = probe(args.video)
    plan = json.loads(args.plan.read_text(encoding="utf-8"))
    kept = keep_intervals(plan.get("approved_cuts", []), duration)
    chapters = []
    for item in plan.get("chapters", []):
        start, title = float(item["start"]), item["title"].strip()
        if not math.isfinite(start) or not 0 <= start < duration or not title:
            raise ValueError("A chapter needs a valid source timestamp and a title.")
        chapters.append({"start": start, "end": min(start + .1, duration), "text": title})
    caption_sets = []
    for field, name, lang in (("captions", "Korean.srt", "kor"), ("english_captions", "English.srt", "eng")):
        rows = align(segment_rows(plan.get(field, []), duration), kept)
        if rows:
            caption_sets.append((name, lang, rows))
    args.out.mkdir(parents=True, exist_ok=False)
    command = ["ffmpeg", "-hide_banner", "-nostdin", "-n", "-i", str(args.video)]
    for name, _, rows in caption_sets:
        file = args.out / name
        file.write_text(srt(rows), encoding="utf-8")
        command += ["-i", str(file)]
    chain = []
    for index, (start, end) in enumerate(kept):
        chain += [f"[0:v:0]trim=start={start}:end={end},setpts=PTS-STARTPTS[v{index}]",
                  f"[0:a:0]atrim=start={start}:end={end},asetpts=PTS-STARTPTS[a{index}]"]
    joins = "".join(f"[v{i}][a{i}]" for i in range(len(kept)))
    chain.append(f"{joins}concat=n={len(kept)}:v=1:a=1[outv][outa]")
    target = args.out / "lecture.mp4"
    current_video = "outv"
    raw_highlights = plan.get("highlights", [])
    clean_highlights = segment_rows(raw_highlights, duration)
    for raw, checked in zip(raw_highlights, clean_highlights):
        if "nodes" in raw:
            nodes = raw["nodes"]
            if not isinstance(nodes, list) or not 2 <= len(nodes) <= 3 or not all(
                isinstance(node, str) and 1 <= len(node) <= 24 for node in nodes
            ):
                raise ValueError("잘못된 개념 순서입니다.")
            checked["nodes"] = nodes
    highlights = align(clean_highlights, kept)
    if highlights:
        from PIL import ImageFont

        font_path = getattr(args, "font", None)
        if not font_path:
            candidates = [
                Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts/malgun.ttf",
                Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"),
            ]
            font_path = next((path for path in candidates if path.is_file()), None)
        if not font_path:
            raise ValueError("강조 그래픽을 렌더링할 한국어 글꼴을 설정하세요.")
        if len(highlights) > 120:
            raise ValueError("영상 강조 구간은 최대 120개까지 렌더링할 수 있습니다.")
        font = ImageFont.truetype(str(font_path), 29)
        probe_stream = json.loads(run(
            "ffprobe", "-v", "error", "-select_streams", "v:0",
            "-show_entries", "stream=width,height", "-of", "json", str(args.video),
        ))["streams"][0]
        with TemporaryDirectory() as workspace:
            input_index = 1 + len(caption_sets)
            for index, row in enumerate(highlights):
                nodes = row.get("nodes")
                steps = len(nodes) if nodes else 1
                for step in range(steps):
                    image = diagram_frame(nodes, step, font) if nodes else highlight_frame(row["text"], font)
                    overlay = Path(workspace) / f"{index}-{step}.png"
                    image.save(overlay)
                    command += ["-i", str(overlay)]
                    scaled_width = max(48, int(image.width * probe_stream["width"] / 1280))
                    next_video = f"overlay{index}_{step}"
                    interval = (row["end"] - row["start"]) / steps
                    start, end = row["start"] + interval * step, row["start"] + interval * (step + 1)
                    chain.append(f"[{input_index}:v]scale={scaled_width}:-1[badge{index}_{step}]")
                    chain.append(f"[{current_video}][badge{index}_{step}]overlay=x=W-w-W/40:y=H/25:"
                                 f"enable='gte(t,{start:.4f})*lt(t,{end:.4f})'[{next_video}]")
                    current_video = next_video
                    input_index += 1
            write_movie(command, chain, current_video, caption_sets, target)
    else:
        write_movie(command, chain, current_video, caption_sets, target)
    expected = sum(end - start for start, end in kept)
    if abs(probe(target) - expected) > .25:
        raise ValueError("Export duration does not match the approved plan.")
    run("ffmpeg", "-hide_banner", "-nostdin", "-n", "-i", str(target), "-frames:v", "1", "-update", "1",
        str(args.out / "thumbnail.jpg"))
    chapter_lines = [f"{timestamp(row['start']).split(',')[0]} {row['text']}" for row in align(chapters, kept)]
    (args.out / "youtube-description.txt").write_text(
        f"{plan.get('title', args.video.stem)}\n\n{plan.get('description', '')}\n\n" + "\n".join(chapter_lines) +
        "\n\n공개 설정: 일부 공개 (수동 업로드)\n", encoding="utf-8")
    streams = json.loads(run("ffprobe", "-v", "error", "-show_streams", "-of", "json", str(target)))["streams"]
    actual_tracks = sum(stream["codec_type"] == "subtitle" for stream in streams)
    if actual_tracks != len(caption_sets):
        raise ValueError("렌더링한 MP4에서 자막 트랙이 누락되었습니다.")
    write_json(args.out / "render-check.json", {
        "duration": probe(target), "expected_seconds": expected, "subtitle_tracks": actual_tracks,
        "rendered_highlights": len(highlights),
        "rendered_diagrams": sum(bool(row.get("nodes")) for row in highlights),
    })


def highlight_frame(phrase, font):
    from PIL import Image, ImageDraw

    width = min(950, max(180, int(font.getlength(phrase)) + 44))
    image = Image.new("RGBA", (width, 56), (15, 45, 54, 232))
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, 4, 55), fill=(170, 232, 200, 255))
    while font.getlength(phrase) > width - 32:
        phrase = phrase[:-2] + "…"
    draw.text((19, 28), phrase, font=font, anchor="lm", fill=(245, 250, 246, 255))
    return image


def diagram_frame(nodes, active, font):
    from PIL import Image, ImageDraw

    width = 850
    image = Image.new("RGBA", (width, 94), (15, 45, 54, 238))
    draw = ImageDraw.Draw(image)
    gap = 28
    cell = (width - 36 - gap * (len(nodes) - 1)) // len(nodes)
    for index, node in enumerate(nodes):
        x = 18 + index * (cell + gap)
        reached = index <= active
        fill = (170, 232, 200, 255) if reached else (40, 75, 84, 255)
        text = (15, 45, 54, 255) if reached else (225, 238, 231, 255)
        draw.rounded_rectangle((x, 18, x + cell, 76), radius=8, fill=fill)
        while font.getlength(node) > cell - 16:
            node = node[:-2] + "…"
        draw.text((x + cell / 2, 47), node, font=font, anchor="mm", fill=text)
        if index + 1 < len(nodes):
            draw.line((x + cell + 5, 47, x + cell + gap - 6, 47), fill=fill, width=2)
            draw.polygon(((x + cell + gap - 6, 47), (x + cell + gap - 13, 42), (x + cell + gap - 13, 52)), fill=fill)
    return image


def write_movie(command, chain, video, caption_sets, target):
    command += ["-filter_complex_threads", "1"]
    command += ["-map", f"[{video}]", "-map", "[outa]"]
    for index, (_, language, _) in enumerate(caption_sets):
        command += ["-map", f"{index + 1}:0", f"-metadata:s:s:{index}", f"language={language}"]
    command += ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-c:s", "mov_text",
                "-map_metadata", "-1", "-movflags", "+faststart", str(target)]
    with TemporaryDirectory() as workspace:
        filters = Path(workspace) / "filters.txt"
        filters.write_text(";".join(chain), encoding="ascii")
        run(*command[:4], "-filter_complex_script", str(filters), *command[4:], timeout=7200)



parser = argparse.ArgumentParser(description=__doc__)
actions = parser.add_subparsers(dest="mode", required=True)
analyzer = actions.add_parser("analyze")
analyzer.add_argument("video", type=Path)
analyzer.add_argument("pdf", type=Path)
analyzer.add_argument("out", type=Path)
analyzer.add_argument("--transcript", type=Path)
analyzer.add_argument("--glossary", type=Path)
analyzer.add_argument("--model", default="small")
editor = actions.add_parser("render")
editor.add_argument("video", type=Path)
editor.add_argument("plan", type=Path)
editor.add_argument("out", type=Path)
if __name__ == "__main__":
    options = parser.parse_args()
    try:
        (analyze if options.mode == "analyze" else render)(options)
    except (ValueError, OSError, KeyError, ImportError, subprocess.SubprocessError) as error:
        parser.exit(1, f"{type(error).__name__}: {error}\n")
