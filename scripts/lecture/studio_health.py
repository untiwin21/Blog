"""Check the owner's existing local media and model setup without installing anything."""

import importlib.util
import os
from pathlib import Path
import shutil
import subprocess
import sys

from studio_pipeline import ModelUnavailable, StudioModel


def preflight(settings):
    checks = []

    def add(name, ready, help_text, *, scope="all"):
        checks.append({"name": name, "status": "ready" if ready else "missing",
                       "help": "" if ready else help_text, "scope": scope})

    add("Python 3.10+", sys.version_info >= (3, 10), "Windows Python 3.10 이상으로 실행하세요.")
    add("Pillow", importlib.util.find_spec("PIL") is not None, "현재 Python 환경에 Pillow를 설치하세요.", scope="lecture")
    add("faster-whisper", importlib.util.find_spec("faster_whisper") is not None,
        "현재 Python 환경에 faster-whisper를 설치하세요.", scope="lecture")
    add("Matplotlib MathText", importlib.util.find_spec("matplotlib") is not None,
        "독립 수식 장면을 사용하려면 현재 Python 환경에 Matplotlib을 설치하세요.", scope="composition")
    whisper = settings.get("whisper", "")
    add("Whisper model", bool(whisper and (Path(whisper) / "model.bin").is_file()),
        "설정에서 model.bin이 들어 있는 faster-whisper 모델 폴더를 지정하세요.", scope="lecture")
    for command in ("ffmpeg", "ffprobe", "pdftotext", "pdftoppm", "pdfinfo"):
        scope = "lecture" if command in {"ffmpeg", "ffprobe", "pdftoppm"} else "all"
        add(command, shutil.which(command) is not None,
            f"{command}을 실행할 수 있도록 FFmpeg 또는 Poppler의 bin 폴더를 PATH에 추가하세요.", scope=scope)
    add("Node.js", shutil.which("node") is not None,
        "Node.js와 프로젝트의 Node 의존성을 설치하세요.", scope="pdf")
    chromium = os.environ.get("LECTURE_CHROMIUM")
    has_chromium = bool(chromium and Path(chromium).is_file())
    if not chromium and shutil.which("node"):
        repo = Path(__file__).resolve().parents[2]
        try:
            result = subprocess.run(["node", "--input-type=module", "-e",
                                     "import {chromium} from 'playwright-core';"
                                     "import {existsSync} from 'node:fs';"
                                     "process.exit(existsSync(chromium.executablePath())?0:1)"],
                                    cwd=repo, timeout=5, capture_output=True)
            has_chromium = result.returncode == 0
        except (OSError, subprocess.SubprocessError):
            pass
    add("Chromium", has_chromium, "Playwright Chromium을 준비하거나 LECTURE_CHROMIUM에 브라우저 실행 경로를 설정하세요.", scope="pdf")
    try:
        StudioModel(settings.get("model")).available()
    except (ModelUnavailable, KeyError, ValueError, OSError) as error:
        add("Ollama", False, str(error) + " Ollama를 켜고 설치된 모델 이름을 지정하세요.")
    else:
        add("Ollama", True, "")
    return {"worker": "connected", "checks": checks}
