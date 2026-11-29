"""Local, non-cloned voices for optional Studio narration."""

from pathlib import Path
import subprocess
import tempfile


def voices(language):
    if language == "en":
        try:
            filters = subprocess.run(["ffmpeg", "-hide_banner", "-filters"], text=True,
                                     capture_output=True, timeout=5).stdout
            return "flite" if "flite" in filters else None
        except (OSError, subprocess.SubprocessError):
            return None
    try:
        result = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-File",
             str(Path(__file__).with_name("windows_narration.ps1")), "-Probe", "-Locale", "ko-KR"],
            capture_output=True, timeout=12,
        )
        return "windows-ko" if result.returncode == 0 else None
    except (OSError, subprocess.SubprocessError):
        return None


def speech_file(text, target, engine):
    text = text.strip()
    if not 3 <= len(text) <= 220 or any(ord(c) < 32 for c in text):
        raise ValueError("보충 음성 대본에 허용하지 않는 길이나 문자가 있습니다.")
    target = Path(target).resolve()
    with tempfile.TemporaryDirectory() as folder:
        source = Path(folder) / "narration.txt"
        source.write_text(text, encoding="utf-8")
        if engine == "flite":
            # Use a fixed relative path so text never enters FFmpeg's filter grammar.
            command = ["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi",
                       "-i", "flite=textfile=narration.txt:voice=slt", str(target)]
        elif engine == "windows-ko":
            command = ["powershell.exe", "-NoProfile", "-NonInteractive", "-File",
                       str(Path(__file__).with_name("windows_narration.ps1")),
                       "-Locale", "ko-KR", "-Source", str(source), "-Destination", str(target)]
        else:
            raise ValueError("지원하는 로컬 합성 음성을 지정하세요.")
        subprocess.run(command, cwd=folder, check=True, timeout=30, capture_output=True)
