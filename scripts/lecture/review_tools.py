"""Evidence and signal checks for Studio. No recording or personal text is sent to sources."""

from array import array
import difflib
from html.parser import HTMLParser
from math import log10, sqrt
from pathlib import Path
import re
from statistics import median, quantiles
import subprocess
from tempfile import TemporaryDirectory
import urllib.request


REFERENCES = (
    (r"bellman|value iteration|policy iteration|gridworld|강화학습",
     "Sutton & Barto, Reinforcement Learning, Ch. 4",
     "https://web.stanford.edu/class/psych209/Readings/SuttonBartoIPRLBook2ndEd.pdf",
     r"value iteration|policy evaluation|policy iteration"),
    (r"step response|damping ratio|overshoot|감쇠비|오버슈트",
     "University of Michigan Control Tutorials, System Analysis",
     "https://ctms.engin.umich.edu/CTMS/index.php?example=Introduction&section=SystemAnalysis",
     r"second.order|damping ratio|overshoot|natural frequency"),
    (r"forward kinematics|two.link|2r robot|순기구학",
     "Lynch & Park, Modern Robotics, 2R example",
     "https://hades.mech.northwestern.edu/images/7/7e/MR-2up-v2.pdf",
     r"2r robot|forward kinematics"),
)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_args, **_kwargs):
        return None


class BodyText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.data = []
        self.ignored = set()

    def handle_starttag(self, tag, _attrs):
        if tag in {"script", "style", "nav"}:
            self.ignored.add(tag)

    def handle_endtag(self, tag):
        self.ignored.discard(tag)

    def handle_data(self, data):
        if not self.ignored:
            self.data.append(data)


def external_references(pages):
    content = " ".join(pages)
    opener = urllib.request.build_opener(NoRedirect())
    checked = []
    for topic, title, url, selectors in REFERENCES:
        if not re.search(topic, content, re.I):
            continue
        record = {"title": title, "url": url, "status": "unavailable", "excerpts": []}
        try:
            request = urllib.request.Request(url, headers={"User-Agent": "TW Lecture Studio education reference retrieval"})
            with opener.open(request, timeout=7) as response:
                raw = response.read(16 * 1024 ** 2 + 1)
            if len(raw) > 16 * 1024 ** 2:
                checked.append(record)
                continue
            if raw.startswith(b"%PDF-"):
                with TemporaryDirectory() as directory:
                    path = Path(directory) / "reference.pdf"
                    path.write_bytes(raw)
                    text = subprocess.run(["pdftotext", "-layout", str(path), "-"], check=True,
                                          capture_output=True, text=True, timeout=40).stdout
            else:
                parser = BodyText()
                parser.feed(raw.decode("utf-8", errors="replace"))
                text = " ".join(parser.data)
            text = " ".join(text.split())
            candidates = [text[max(0, match.start() - 130):match.end() + 420].strip()
                          for match in re.finditer(selectors, text, re.I)]
            record["excerpts"] = list(dict.fromkeys(candidates[2:10] or candidates[:2]))
            if record["excerpts"]:
                record["status"] = "consulted"
        except (OSError, ValueError, subprocess.SubprocessError):
            pass
        checked.append(record)
    return checked


def apply_caption_correction(original, proposed, quote, page_text):
    """Accept only a spacing/case fix or one near-spelling of a unique named term."""
    if quote not in page_text or proposed == original or re.findall(r"\d+", original) != re.findall(r"\d+", proposed):
        return False
    if re.sub(r"\s+", "", original).casefold() == re.sub(r"\s+", "", proposed).casefold():
        return True
    before = re.findall(r"\w+|[^\w\s]", original)
    after = re.findall(r"\w+|[^\w\s]", proposed)
    if len(before) != len(after):
        return False
    edits = [(a, b) for a, b in zip(before, after) if a != b]
    if len(edits) != 1:
        return False
    a, b = edits[0]
    if not re.fullmatch(r"[A-Za-z]{5,24}", a) or not re.fullmatch(r"[A-Z][A-Za-z]{4,23}", b):
        return False
    if not re.search(r"\b" + re.escape(b) + r"\b", quote) or re.search(r"\b" + re.escape(a) + r"\b", page_text, re.I):
        return False
    edits = difflib.SequenceMatcher(None, a.casefold(), b.casefold(), autojunk=False).get_opcodes()
    return sum(max(end - start, right - left) for operation, start, end, left, right in edits if operation != "equal") == 1


def signal_metrics(video, transcript, silences):
    sample_rate = 4000
    captured = []
    pitches = []
    copy = subprocess.Popen(["ffmpeg", "-nostdin", "-v", "error", "-i", str(video), "-vn", "-ac", "1",
                             "-ar", str(sample_rate), "-f", "s16le", "pipe:1"], stdout=subprocess.PIPE)
    try:
        while block := copy.stdout.read(sample_rate * 2):
            samples = array("h")
            samples.frombytes(block[:len(block) // 2 * 2])
            if len(samples) < 1000:
                continue
            window = samples[:800]
            average = sum(window) / len(window)
            clean = [(value - average) / 32768 for value in window]
            rms = sqrt(sum(value ** 2 for value in clean) / len(clean))
            if rms < .006:
                continue
            captured.append(20 * log10(rms))
            left = clean[:720]
            power = sum(v * v for v in left)
            scores = [(lag, sum(a * b for a, b in zip(left, clean[lag:lag + len(left)])) /
                       max(1e-9, sqrt(power * sum(v*v for v in clean[lag:lag + len(left)]))))
                      for lag in range(9, 67)]
            candidates = [(lag, score) for i, (lag, score) in enumerate(scores)
                          if 0 < i < len(scores) - 1 and score >= .73 and score > scores[i - 1][1] and score >= scores[i + 1][1]]
            if candidates:
                best = max(score for _, score in candidates)
                lag = next(lag for lag, score in candidates if score >= best * .92)
                pitches.append(sample_rate / lag)
        if copy.wait(timeout=10):
            return {"status": "unavailable"}
    finally:
        copy.stdout.close()
        if copy.poll() is None:
            copy.kill()
            copy.wait()
    speech_seconds = sum(row["end"] - row["start"] for row in transcript)
    measures = {"status": "measured", "sampled_windows": len(captured), "pitched_windows": len(pitches),
                "silence_seconds": round(sum(row["end"] - row["start"] for row in silences), 2),
                "transcript_words_per_minute": round(60 * sum(len(row["text"].split()) for row in transcript) / speech_seconds, 1) if speech_seconds else None,
                "method": "전사 구간 어절·단어, FFmpeg 침묵 구간, 매초 0.2초 RMS와 자기상관 후보"}
    if len(captured) >= 3:
        measures["rms_dbfs_median"] = round(median(captured), 1)
        bounds = quantiles(captured, n=10, method="inclusive")
        measures["rms_dbfs_10th_to_90th_range"] = round(bounds[-1] - bounds[0], 1)
    if len(pitches) >= 3:
        measures["pitch_hz_median_estimate"] = round(median(pitches), 1)
        bounds = quantiles(pitches, n=10, method="inclusive")
        measures["pitch_hz_10th_to_90th_range"] = round(bounds[-1] - bounds[0], 1)
    return measures
