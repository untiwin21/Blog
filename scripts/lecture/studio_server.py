"""Serve the private lecture workspace and run its persistent queue on the owner's PC."""

import argparse
from datetime import datetime, timezone
from hmac import compare_digest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import sys
import threading
from urllib.parse import urlsplit
import uuid
import webbrowser

from studio_pipeline import ModelUnavailable, atomic_json, process_job
from studio_health import preflight


STATIC = Path(__file__).with_name("studio")
ID = re.compile(r"[a-f0-9]{32}")
MAX_SOURCE_BYTES = 32 * 1024 ** 2
MAX_VIDEO_BYTES = 5 * 1024 ** 3
RESULTS = {
    "analysis": "results/analysis.json",
    "timeline": "results/edit-plan.json",
    "transcript": "results/transcript.json",
    "final-timeline": "results/video/timeline.json",
    "export-check": "results/video/render-check.json",
    "mp4": "results/video/lecture.mp4",
    "ko.srt": "results/video/Korean.srt",
    "en.srt": "results/video/English.srt",
    "thumbnail.jpg": "results/video/thumbnail.jpg",
    "youtube.txt": "results/video/youtube-description.txt",
    "lecture.pdf": "results/lecture.pdf",
    "pdf-review": "results/pdf-review.json",
    "blog.md": "results/blog-draft.md",
    "blog-status": "results/blog-status.json",
}


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


class Queue:
    def __init__(self, root):
        self.root = root
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.lock = threading.Lock()
        self.wake = threading.Event()
        self.stopping = threading.Event()

    def jobs(self):
        return sorted(folder for folder in self.root.iterdir()
                      if ID.fullmatch(folder.name) and not folder.is_symlink() and (folder / "state.json").is_file())

    def set_state(self, folder, state, error=None):
        atomic_json(folder / "state.json", {"state": state, "error": error})

    def snapshot(self, folder):
        metadata = load(folder / "input.json")
        files = {key: value for key, value in RESULTS.items() if (folder / value).is_file()}
        # The PDF only becomes downloadable after both the render and its QA record exist.
        if "pdf-review" not in files:
            files.pop("lecture.pdf", None)
        if "timeline" not in files:
            files.pop("analysis", None)
        return {**metadata, **load(folder / "state.json"), "id": folder.name, "files": sorted(files)}

    def configuration(self):
        file = self.root / "settings.json"
        return load(file) if file.exists() else {}

    def create(self, raw):
        kind, language = raw.get("kind"), raw.get("language", "ko")
        if kind not in {"lecture", "pdf", "blog"} or language not in {"ko", "en"}:
            raise ValueError("지원하는 작업 유형 또는 언어를 선택하세요.")
        subject = raw.get("subject")
        if not isinstance(subject, str) or not subject.strip() or len(subject) > 160:
            raise ValueError("원본 자료 이름을 확인하세요.")
        folder = self.root / uuid.uuid4().hex
        folder.mkdir(mode=0o700)
        atomic_json(folder / "input.json", {
            "kind": kind, "subject": subject, "language": language,
            "created": datetime.now(timezone.utc).isoformat(),
        })
        self.set_state(folder, "upload")
        return folder

    def enqueue(self, folder):
        with self.lock:
            state = load(folder / "state.json")["state"]
            if state not in {"upload", "waiting", "failed"}:
                raise ValueError("이미 등록 또는 처리 중인 작업입니다.")
            kind = load(folder / "input.json")["kind"]
            if not (folder / "source").is_file() or (kind == "lecture" and not (folder / "recording").is_file()):
                raise ValueError("필수 원본 파일이 없습니다.")
            self.set_state(folder, "queued")
        self.wake.set()

    def worker(self):
        for folder in self.jobs():
            if load(folder / "state.json")["state"] in {"starting", "transcribing", "analyzing", "rendering", "pdf", "blog"}:
                self.set_state(folder, "queued")
        while not self.stopping.is_set():
            for folder in sorted(self.jobs(), key=lambda folder: load(folder / "input.json")["created"]):
                if self.stopping.is_set():
                    return
                with self.lock:
                    if load(folder / "state.json")["state"] != "queued":
                        continue
                    self.set_state(folder, "starting")
                try:
                    process_job(folder, self.configuration(), lambda state: self.set_state(folder, state))
                except ModelUnavailable as error:
                    self.set_state(folder, "waiting", str(error))
                except subprocess.SubprocessError:
                    self.set_state(folder, "failed", "원본 분석 또는 렌더링 도구 실행에 실패했습니다. 파일 형식과 설치된 도구를 확인하세요.")
                except (ValueError, AttributeError, KeyError, TypeError, RuntimeError, OSError) as error:
                    message = str(error) if type(error) is ValueError else "작업 단계 실행에 실패했습니다. 모델 응답과 설치 상태를 확인하세요."
                    self.set_state(folder, "failed", message[:240])
                else:
                    self.set_state(folder, "ready")
            self.wake.wait(2)
            self.wake.clear()


class Server(ThreadingHTTPServer):
    def __init__(self, address, queue, token):
        super().__init__(address, StudioRequest)
        self.queue = queue
        self.token = token
        self.origin = f"http://127.0.0.1:{self.server_port}"


class StudioRequest(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass  # Do not put project names, paths, or sessions into access logs.

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'")
        super().end_headers()

    def respond(self, status, content):
        body = json.dumps(content, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def handle_request(self, method):
        if self.headers.get("Host") != urlsplit(self.server.origin).netloc:
            self.respond(403, {"error": "허용된 로컬 주소를 사용하세요."})
            return
        path = urlsplit(self.path).path
        if method == "GET" and path in {"/", "/studio.css", "/studio.js"}:
            self.file(STATIC / ({"/": "index.html"}.get(path, path[1:])), inline=True)
            return
        if method != "GET" and self.headers.get("Origin") != self.server.origin:
            self.respond(403, {"error": "Studio에서 시작한 요청만 허용합니다."})
            return
        cookie = self.headers.get("Cookie", "")
        token = next((item.strip().removeprefix("studio=") for item in cookie.split(";")
                      if item.strip().startswith("studio=")), "")
        if path == "/api/session" and method == "POST":
            if not compare_digest(self.headers.get("Authorization", "").encode(), ("Bearer " + self.server.token).encode()):
                self.respond(401, {"error": "Studio 실행 창에서 작업실을 다시 열어 주세요."})
                return
            self.send_response(204)
            self.send_header("Set-Cookie", "studio=" + self.server.token + "; HttpOnly; SameSite=Strict; Path=/; Max-Age=15552000")
            self.end_headers()
            return
        if not compare_digest(token.encode(), self.server.token.encode()):
            self.respond(401, {"error": "Studio 실행 창에서 작업실을 다시 열어 주세요."})
            return
        try:
            self.api(method, path)
        except (ValueError, KeyError, TypeError, UnicodeError) as error:
            self.respond(400, {"error": str(error)})
        except FileNotFoundError:
            self.respond(404, {"error": "해당 프로젝트 또는 결과를 찾을 수 없습니다."})
        except (BrokenPipeError, ConnectionResetError):
            pass

    def do_GET(self):
        self.handle_request("GET")

    def do_POST(self):
        self.handle_request("POST")

    def do_PUT(self):
        self.handle_request("PUT")

    def json_body(self):
        length = int(self.headers.get("Content-Length", "0"))
        if not 0 < length <= 16_384:
            raise ValueError("요청 크기가 올바르지 않습니다.")
        document = json.loads(self.rfile.read(length))
        if not isinstance(document, dict):
            raise ValueError("요청은 JSON 객체여야 합니다.")
        return document

    def api(self, method, path):
        queue = self.server.queue
        parts = path.strip("/").split("/")
        if path == "/api/health" and method == "GET":
            self.respond(200, preflight(queue.configuration()))
            return
        if path == "/api/settings":
            if method == "GET":
                self.respond(200, queue.configuration())
                return
            if method == "POST":
                raw = self.json_body()
                configuration = {}
                for key in ("model", "whisper", "font"):
                    value = raw.get(key, "")
                    if not isinstance(value, str) or len(value) > 400 or any(ord(char) < 32 for char in value):
                        raise ValueError("모델 설정 형식이 올바르지 않습니다.")
                    configuration[key] = value.strip()
                with queue.lock:
                    atomic_json(queue.root / "settings.json", configuration)
                self.respond(200, configuration)
                return
        if path == "/api/jobs":
            if method == "GET":
                jobs = sorted((queue.snapshot(folder) for folder in queue.jobs()), key=lambda row: row["created"], reverse=True)
                self.respond(200, jobs)
                return
            if method == "POST":
                self.respond(201, {"id": queue.create(self.json_body()).name})
                return
        if len(parts) != 4 or parts[:2] != ["api", "jobs"] or not ID.fullmatch(parts[2]):
            self.respond(404, {"error": "지원하지 않는 경로입니다."})
            return
        folder = queue.root / parts[2]
        if folder.is_symlink() or not (folder / "state.json").is_file():
            raise FileNotFoundError
        action = parts[-1]
        if method == "PUT" and action in {"source", "recording"}:
            self.upload(folder, action)
        elif method == "POST" and action == "run":
            queue.enqueue(folder)
            self.respond(202, {"state": "queued"})
        elif method == "GET" and action == "original":
            self.file(folder / "recording", inline=True, mime="video/mp4")
        elif method == "GET" and action in queue.snapshot(folder)["files"]:
            self.file(folder / RESULTS[action], inline=action in {"mp4", "lecture.pdf", "analysis", "timeline", "pdf-review", "export-check"},
                      mime="video/mp4" if action == "mp4" else None)
        else:
            self.respond(404, {"error": "결과가 아직 준비되지 않았습니다."})

    def upload(self, folder, name):
        maximum = MAX_VIDEO_BYTES if name == "recording" else MAX_SOURCE_BYTES
        length = int(self.headers.get("Content-Length", "0"))
        if not 0 < length <= maximum:
            raise ValueError("지원하지 않는 파일 크기입니다.")
        self.connection.settimeout(30)
        path = folder / name
        temporary = folder / (name + "-" + uuid.uuid4().hex + ".part")
        try:
            with temporary.open("xb") as stream:
                remaining = length
                while remaining:
                    block = self.rfile.read(min(remaining, 1024 ** 2))
                    if not block:
                        raise ValueError("파일 전송이 완료되지 않았습니다.")
                    stream.write(block)
                    remaining -= len(block)
            with self.server.queue.lock:
                if load(folder / "state.json")["state"] != "upload":
                    raise ValueError("이미 접수된 프로젝트의 원본은 변경할 수 없습니다.")
                temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)
        self.respond(200, {"saved": True})

    def file(self, path, *, inline=False, mime=None):
        with path.open("rb") as source:
            size = path.stat().st_size
            start, end = 0, size - 1
            header = self.headers.get("Range")
            if header:
                request = re.fullmatch(r"bytes=(\d*)-(\d*)", header)
                if not request or not any(request.groups()):
                    self.send_error(416)
                    return
                left, right = request.groups()
                if left:
                    start, end = int(left), min(end, int(right)) if right else end
                else:
                    start = max(0, size - int(right))
                if not 0 <= start <= end < size:
                    self.send_error(416)
                    return
            self.send_response(206 if header else 200)
            self.send_header("Content-Type", mime or mimetypes.guess_type(path)[0] or "application/octet-stream")
            self.send_header("Content-Length", str(end - start + 1))
            self.send_header("Accept-Ranges", "bytes")
            if header:
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            if not inline:
                self.send_header("Content-Disposition", f'attachment; filename="{path.name}"')
            self.end_headers()
            if not header:
                shutil.copyfileobj(source, self.wfile, 256 * 1024)
                return
            source.seek(start)
            remaining = end - start + 1
            while remaining:
                block = source.read(min(remaining, 256 * 1024))
                if not block:
                    break
                self.wfile.write(block)
                remaining -= len(block)


def owner_token(directory):
    path = directory / "session-key"
    try:
        descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        token = path.read_text(encoding="ascii")
        if not re.fullmatch(r"[A-Za-z0-9_-]{43}", token):
            raise ValueError("Studio의 로컬 세션 키 형식이 올바르지 않습니다.")
        return token
    token = secrets.token_urlsafe(32)
    with os.fdopen(descriptor, "w", encoding="ascii") as stream:
        stream.write(token)
    return token


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path(os.environ.get("LOCALAPPDATA", Path.home())) / "TW-Lecture-Studio")
    parser.add_argument("--port", type=int, default=8788)
    parser.add_argument("--no-open", action="store_true")
    parser.add_argument("--background", action="store_true")
    parser.add_argument("--install-startup", action="store_true")
    parser.add_argument("--open-existing", action="store_true")
    args = parser.parse_args()
    queue = Queue(args.data.resolve())
    token = owner_token(queue.root)
    if args.install_startup:
        if os.name != "nt":
            raise ValueError("Windows에서만 로그인 시 자동 시작을 설정할 수 있습니다.")
        startup = Path(os.environ["APPDATA"]) / "Microsoft/Windows/Start Menu/Programs/Startup"
        pythonw = Path(sys.executable).with_name("pythonw.exe")
        if not pythonw.is_file():
            raise ValueError("현재 Python 경로에서 pythonw.exe를 찾을 수 없습니다.")
        arguments = subprocess.list2cmdline([str(pythonw), str(Path(__file__).resolve()), "--background",
                                            "--data", str(queue.root), "--port", str(args.port)])
        # Double VBS quotes and invoke the exact, owner-installed executable.
        shortcut = 'CreateObject("WScript.Shell").Run "' + arguments.replace('"', '""') + '", 0, False'
        startup.mkdir(parents=True, exist_ok=True)
        (startup / "TW-Lecture-Studio.vbs").write_bytes(("\ufeff" + shortcut + "\r\n").encode("utf-16-le"))
    if args.open_existing:
        webbrowser.open(f"http://127.0.0.1:{args.port}/#" + token)
        return
    with Server(("127.0.0.1", args.port), queue, token) as server:
        # The port is fixed for the desktop launch shortcut and prevents parallel workers by default.
        worker = threading.Thread(target=queue.worker, daemon=True, name="lecture-queue")
        worker.start()
        url = server.origin + "/#" + token
        if not args.background:
            print("Studio is running on " + server.origin, flush=True)
        if args.background:
            pass
        elif args.no_open:
            print("Open this one-time Studio session in your browser: " + url, flush=True)
        else:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            queue.stopping.set()


if __name__ == "__main__":
    main()
