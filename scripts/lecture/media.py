"""Local lecture analysis and review-driven MP4 export."""

import argparse
import importlib.util
import json
import math
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
from scenes import render_scene, scene_frame, scene_spec
from narration import speech_file
import timeline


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


def composer_available():
    return importlib.util.find_spec("matplotlib") is not None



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
    import numpy as np

    pcm = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", str(video), "-vn",
                          "-ac", "1", "-ar", "16000", "-f", "s16le", "pipe:1"],
                         check=True, capture_output=True, timeout=300).stdout
    audio = np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768
    model = WhisperModel(model_name, device="cpu", compute_type="int8", local_files_only=True)
    segments, _ = model.transcribe(audio, language=language, word_timestamps=True,
                                   initial_prompt=glossary[:1000] or None)
    duration = len(audio) / 16000
    rows = []
    position = 0.0
    for segment in segments:
        words = segment.words or []
        groups = []
        if words:
            group = []
            for word in words:
                group.append(word)
                text = "".join(item.word for item in group)
                if word.word.rstrip().endswith((".", "!", "?", "。")) or word.end - group[0].start >= 9 or len(text) >= 155:
                    groups.append((group[0].start, group[-1].end, text))
                    group = []
            if group:
                groups.append((group[0].start, group[-1].end, "".join(item.word for item in group)))
        else:
            groups.append((segment.start, segment.end, segment.text))
        for raw_start, raw_end, text in groups:
            start, end = round(max(position, raw_start), 4), round(min(duration, raw_end), 4)
            if text.strip() and end - start >= .05:
                rows.append({"start": start, "end": end, "text": text.strip()})
                position = end
    return rows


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


def readable_captions(row, width=34):
    # Preserve technical identifiers when they fit. Break infrequent oversized tokens at width.
    words = re.findall(r"\S+", row["text"].replace("<", "＜").replace(">", "＞"))
    lines = []
    line = ""
    for word in words:
        while len(word) > width:
            if line:
                lines.append(line)
                line = ""
            lines.append(word[:width])
            word = word[width:]
        if line and len(line) + len(word) + 1 > width:
            lines.append(line)
            line = ""
        line = (line + " " + word).strip()
    if line:
        lines.append(line)
    if not lines:
        return []
    combined = ["\n".join(lines[index:index + 2]) for index in range(0, len(lines), 2)]
    total = sum(map(len, combined))
    parts = []
    offset = 0
    duration = row["end"] - row["start"]
    for text in combined:
        start = row["start"] + duration * offset / total
        offset += len(text)
        parts.append({**row, "start": start, "end": row["start"] + duration * offset / total, "text": text})
    return parts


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
    for interval in kept:
        start, end = interval[:2]
        if len(interval) == 3:
            offset = interval[2]
        for row in rows:
            left, right = max(start, row["start"]), min(end, row["end"])
            if right - left >= .08:
                result = {**row, "start": offset + left - start, "end": offset + right - start}
                if "scene" in row:
                    size = row["end"] - row["start"]
                    result.update(start_fraction=(left - row["start"]) / size, end_fraction=(right - row["start"]) / size)
                shifted.append(result)
        offset += end - start
    return shifted


def render(args):
    duration = probe(args.video)
    plan = json.loads(args.plan.read_text(encoding="utf-8"))
    kept = keep_intervals(plan.get("approved_cuts", []), duration)
    timeline_rows = timeline.build(kept, plan.get("inserts", []))
    kept = timeline.positions(timeline_rows)
    insert_rows = [row for row in timeline_rows if row["mode"] == "insert"]
    chapters = []
    for item in plan.get("chapters", []):
        start, title = float(item["start"]), item["title"].strip()
        if not math.isfinite(start) or not 0 <= start < duration or not title:
            raise ValueError("A chapter needs a valid source timestamp and a title.")
        chapters.append({"start": start, "end": min(start + .1, duration), "text": title})
    caption_sets = []
    if plan.get("source_language") == "en":
        tracks = (("captions", "English.srt", "eng"), ("translation_captions", "Korean.srt", "kor"))
    else:
        translation = "translation_captions" if "translation_captions" in plan else "english_captions"
        tracks = (("captions", "Korean.srt", "kor"), (translation, "English.srt", "eng"))
    for field, name, lang in tracks:
        rows = align(segment_rows(plan.get(field, []), duration), kept)
        for insert in insert_rows:
            cues = insert["edit"].get("captions", {}).get(lang, [])
            for cue in segment_rows(cues, insert["output_end"] - insert["output_start"]):
                rows.append({**cue, "start": cue["start"] + insert["output_start"],
                             "end": cue["end"] + insert["output_start"]})
        rows.sort(key=lambda row: row["start"])
        rows = [part for row in rows for part in readable_captions(row)]
        if rows:
            caption_sets.append((name, lang, rows))
    args.out.mkdir(parents=True, exist_ok=False)
    command = ["ffmpeg", "-hide_banner", "-nostdin", "-n", "-i", str(args.video)]
    for name, _, rows in caption_sets:
        file = args.out / name
        file.write_text(srt(rows), encoding="utf-8")
        command += ["-i", str(file)]
    chain = []
    assets = TemporaryDirectory()
    for index, item in enumerate(timeline_rows):
        seconds = item["output_end"] - item["output_start"]
        video_filter = ("scale=1920:1080:force_original_aspect_ratio=decrease:force_divisible_by=2,"
                        "pad=1920:1080:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=30,format=yuv420p")
        if item["mode"] == "source":
            start, end = item["source_start"], item["source_end"]
            chain.extend([f"[0:v:0]trim=start={start}:end={end},setpts=PTS-STARTPTS,{video_filter}[v{index}]",
                          f"[0:a:0]atrim=start={start}:end={end},asetpts=PTS-STARTPTS,"
                          f"aformat=sample_rates=48000:channel_layouts=stereo[a{index}]"])
            continue
        edit = item["edit"]
        clip = Path(assets.name) / f"insert-{index}.mp4"
        render_scene(edit["scene"], clip, seconds)
        video_input = command.count("-i")
        command.extend(["-i", str(clip)])
        chain.append(f"[{video_input}:v:0]setpts=PTS-STARTPTS,{video_filter}[v{index}]")
        speech = edit.get("narration")
        if speech:
            voice = Path(assets.name) / f"insert-{index}.wav"
            speech_file(speech["text"], voice, speech["engine"])
            actual = float(run("ffprobe", "-v", "error", "-show_entries", "format=duration",
                               "-of", "csv=p=0", str(voice)).strip())
            if not .15 <= actual <= seconds:
                raise ValueError(f"Narration does not fit scene anchored at {item['anchor_source']:g}s.")
            audio_input = command.count("-i")
            command.extend(["-i", str(voice)])
            chain.append(f"[{audio_input}:a:0]aformat=sample_rates=48000:channel_layouts=stereo,"
                         f"apad=whole_dur={seconds},atrim=duration={seconds}[a{index}]")
            item["narration_seconds"] = actual
        else:
            chain.append(f"anullsrc=r=48000:cl=stereo,atrim=duration={seconds}[a{index}]")
    joins = "".join(f"[v{i}][a{i}]" for i in range(len(timeline_rows)))
    chain.append(f"{joins}concat=n={len(timeline_rows)}:v=1:a=1[outv][outa]")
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
    raw_scenes = plan.get("scenes", [])
    if not isinstance(raw_scenes, list) or len(raw_scenes) > 32:
        raise ValueError("영상 시각화 구간은 최대 32개까지 렌더링할 수 있습니다.")
    checked_scenes = []
    for row in raw_scenes:
        start, end = row["start"], row["end"]
        if type(start) not in (float, int) or type(end) not in (float, int) or not 0 <= start < end <= duration or not .5 <= end - start <= 16:
            raise ValueError("시각화 타임스탬프가 올바르지 않습니다.")
        checked_scenes.append({**row, "scene": scene_spec(row["scene"])})
    if any(left["end"] > right["start"] for left, right in zip(checked_scenes, checked_scenes[1:])):
        raise ValueError("시각화 구간이 서로 겹칩니다.")
    scenes = [row for row in align(checked_scenes, kept) if row["end"] - row["start"] >= .25]
    raw_narration = plan.get("narrations", [])
    clean_narration = segment_rows(raw_narration, duration)
    for raw, row in zip(raw_narration, clean_narration):
        row["engine"] = raw["engine"]
    narrations = align(clean_narration, kept)
    rendered_narration = []
    if highlights or scenes or narrations:
        from PIL import ImageFont

        font_path = getattr(args, "font", None)
        if not font_path:
            candidates = [
                Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts/malgun.ttf",
                Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"),
            ]
            font_path = next((path for path in candidates if path.is_file()), None)
        if highlights and not font_path:
            raise ValueError("강조 그래픽을 렌더링할 한국어 글꼴을 설정하세요.")
        if len(highlights) > 120:
            raise ValueError("영상 강조 구간은 최대 120개까지 렌더링할 수 있습니다.")
        font = ImageFont.truetype(str(font_path), 29) if highlights else None
        with TemporaryDirectory() as workspace:
            input_index = command.count("-i")
            for index, row in enumerate(highlights):
                nodes = row.get("nodes")
                steps = len(nodes) if nodes else 1
                for step in range(steps):
                    image = diagram_frame(nodes, step, font) if nodes else highlight_frame(row["text"], font)
                    overlay = Path(workspace) / f"{index}-{step}.png"
                    image.save(overlay)
                    command += ["-i", str(overlay)]
                    scaled_width = max(48, int(image.width * 1920 / 1280))
                    next_video = f"overlay{index}_{step}"
                    interval = (row["end"] - row["start"]) / steps
                    start, end = row["start"] + interval * step, row["start"] + interval * (step + 1)
                    chain.append(f"[{input_index}:v]scale={scaled_width}:-1[badge{index}_{step}]")
                    chain.append(f"[{current_video}][badge{index}_{step}]overlay=x=W-w-W/40:y=H/25:"
                                 f"enable='gte(t,{start:.4f})*lt(t,{end:.4f})'[{next_video}]")
                    current_video = next_video
                    input_index += 1
            for index, row in enumerate(scenes):
                start, end = row["start"], row["end"]
                clip = Path(workspace) / f"scene-{index}.mp4"
                render_scene(row["scene"], clip, end - start, row["start_fraction"], row["end_fraction"])
                command += ["-i", str(clip)]
                width = max(96, int(1920 * .53)) // 2 * 2
                next_video = f"scened{index}"
                chain.append(f"[{input_index}:v]scale={width if row.get('mode') != 'fullscreen' else 1920}:-2,setpts=PTS-STARTPTS+{start:.6f}/TB[scene{index}]")
                position = "x=0:y=0" if row.get("mode") == "fullscreen" else "x=W-w-W/32:y=(H-h)/2"
                chain.append(f"[{current_video}][scene{index}]overlay={position}:"
                             f"eof_action=pass:enable='gte(t,{start:.6f})*lt(t,{end:.6f})'[{next_video}]")
                current_video = next_video
                input_index += 1
            current_audio = "outa"
            for index, row in enumerate(narrations[:24]):
                wav = Path(workspace) / f"voice-{index}.wav"
                try:
                    speech_file(row["text"], wav, row["engine"])
                    seconds = float(run("ffprobe", "-v", "error", "-show_entries", "format=duration",
                                        "-of", "csv=p=0", str(wav)).strip())
                except (ValueError, OSError, subprocess.SubprocessError):
                    continue
                if not .15 <= seconds <= row["end"] - row["start"]:
                    continue
                command += ["-i", str(wav)]
                delay = round(row["start"] * 1000)
                next_audio = f"spoken{index}"
                chain.append(f"[{input_index}:a]aresample=48000,volume=-5dB,adelay={delay}:all=1[voice{index}]")
                chain.append(f"[{current_audio}][voice{index}]amix=inputs=2:duration=first:normalize=0[{next_audio}]")
                current_audio = next_audio
                rendered_narration.append({"start": row["start"], "end": row["start"] + seconds, "engine": row["engine"]})
                input_index += 1
            write_movie(command, chain, current_video, caption_sets, target, current_audio)
    else:
        write_movie(command, chain, current_video, caption_sets, target)
    assets.cleanup()
    expected = timeline_rows[-1]["output_end"]
    if abs(probe(target) - expected) > .25:
        raise ValueError("Export duration does not match the approved plan.")
    make_thumbnail(target, args.out / "thumbnail.jpg", plan.get("title", args.video.stem), scenes)
    output_chapters = align(chapters, kept)
    output_chapters.extend({"start": row["output_start"], "text": row["edit"]["title"]}
                           for row in insert_rows if row["edit"].get("title"))
    chapter_lines = [f"{timestamp(row['start']).split(',')[0]} {row['text']}"
                     for row in sorted(output_chapters, key=lambda row: row["start"])]
    (args.out / "youtube-description.txt").write_text(
        f"{plan.get('title', args.video.stem)}\n\n{plan.get('description', '')}\n\n" + "\n".join(chapter_lines) +
        "\n\n공개 설정: 일부 공개 (수동 업로드)\n", encoding="utf-8")
    streams = json.loads(run("ffprobe", "-v", "error", "-show_streams", "-of", "json", str(target)))["streams"]
    actual_tracks = sum(stream["codec_type"] == "subtitle" for stream in streams)
    if actual_tracks != len(caption_sets):
        raise ValueError("렌더링한 MP4에서 자막 트랙이 누락되었습니다.")
    write_json(args.out / "timeline.json", [
        {**{key: value for key, value in row.items() if key != "edit"},
         **({"title": row["edit"].get("title"), "visual": row["edit"]["scene"]["kind"],
             **({"evidence": row["edit"]["evidence"]} if row["edit"].get("evidence") else {})} if "edit" in row else {})}
        for row in timeline_rows
    ])
    write_json(args.out / "render-check.json", {
        "status": "complete" if len(rendered_narration) == len(narrations) else "partial",
        "independent_scenes": len(insert_rows),
        "independent_narrations": sum("narration_seconds" in row for row in insert_rows),
        "duration": probe(target), "expected_seconds": expected, "subtitle_tracks": actual_tracks,
        "rendered_highlights": len(highlights),
        "rendered_diagrams": sum(bool(row.get("nodes")) for row in highlights),
        "rendered_scenes": [{"kind": row["scene"]["kind"], "start": row["start"], "end": row["end"]} for row in scenes],
        "rendered_narration": rendered_narration, "requested_narration": len(narrations),
        "failed_narration": [row["start"] for row in narrations
                             if not any(item["start"] == row["start"] for item in rendered_narration)],
        "caption_tracks": [{"language": language, "cues": len(rows),
                            "cues_over_22_characters_per_second": sum(len(row["text"]) / (row["end"] - row["start"]) > 22 for row in rows)}
                           for _, language, rows in caption_sets],
    })


def make_thumbnail(video, output, title, scenes):
    from PIL import Image, ImageDraw, ImageFont

    if scenes:
        image = scene_frame(scenes[0]["scene"], .78)
    else:
        with TemporaryDirectory() as workspace:
            still = Path(workspace) / "frame.png"
            duration = probe(video)
            run("ffmpeg", "-nostdin", "-v", "error", "-ss", str(min(3, duration / 3)), "-i", str(video),
                "-frames:v", "1", "-threads", "1", str(still))
            with Image.open(still) as frame:
                image = frame.convert("RGB")
    poster = Image.new("RGB", (1280, 720), "#123039")
    image.thumbnail((690, 630))
    poster.paste(image, (1280 - image.width - 34, (720 - image.height) // 2))
    draw = ImageDraw.Draw(poster)
    font_path = next((path for path in [Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts/malgun.ttf",
                      Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc")] if path.is_file()), None)
    font = ImageFont.truetype(str(font_path), 51) if font_path else ImageFont.load_default(size=51)
    draw.rectangle((52, 192, 211, 202), fill="#9ce4bf")
    lines = [""]
    for character in title[:95]:
        if draw.textlength(lines[-1] + character, font=font) > 455:
            lines.append("")
        lines[-1] += character
    if len(lines) > 5:
        lines = lines[:5]
        lines[-1] = lines[-1][:-1] + "…"
    draw.multiline_text((52, 245), "\n".join(lines), fill="#f5faf6", font=font, spacing=11)
    poster.save(output, quality=91)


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


def write_movie(command, chain, video, caption_sets, target, audio="outa"):
    command += ["-filter_complex_threads", "1"]
    command += ["-map", f"[{video}]", "-map", f"[{audio}]"]
    for index, (_, language, _) in enumerate(caption_sets):
        command += ["-map", f"{index + 1}:0", f"-metadata:s:s:{index}", f"language={language}"]
    command += ["-c:v", "libx264", "-preset", "veryfast", "-threads", "2", "-pix_fmt", "yuv420p", "-c:a", "aac", "-c:s", "mov_text",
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
