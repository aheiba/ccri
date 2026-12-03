"""Local-only browser GUI around the existing reproducible experimental stages.

The HTTP layer is deliberately small: loopback binding, per-launch CSRF token,
same-origin mutations, constrained file downloads and one sequential worker.
No participant data or experiment contents leave the local machine in demo mode.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import mimetypes
import os
import re
import secrets
import shutil
import sys
import threading
import traceback
import webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .io import now, read_json, read_jsonl, write_json

MAX_UPLOAD = 10 * 1024 * 1024


class Application:
    """Filesystem-backed run history and one background experiment at a time."""

    def __init__(self, root: Path):
        self.root = root.resolve()
        self.output = self.root / "data/outputs"
        self.output.mkdir(parents=True, exist_ok=True)
        self.work = self.root / "work/gui"
        self.work.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.token = secrets.token_urlsafe(32)
        self._live_key = False
        self.job: dict = {"state": "idle", "message": "Ready. Start with the small demo.", "percent": 0}

    def run_path(self, name: str) -> Path:
        if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,120}", name):
            raise ValueError("Invalid experiment name")
        path = (self.output / name).resolve()
        if path.parent != self.output.resolve():
            raise ValueError("Experiment must be inside the results folder")
        return path

    def inventory(self) -> list[dict]:
        runs = []
        for folder in self.output.iterdir():
            if not folder.is_dir() or folder.is_symlink():
                continue
            try:
                manifest = read_json(folder / "manifest.json")
                analysis = sorted(p for p in folder.iterdir() if p.is_dir() and (p / "summary.csv").exists())
                runs.append({"name": folder.name, "status": "results ready" if analysis else manifest["status"],
                             "source": manifest["rating_source"], "simulation": manifest["simulation"],
                             "smoke": bool(manifest.get("smoke_test") or manifest.get("gate_bypassed")),
                             "responses": manifest.get("responses", 0), "started_at": manifest["started_at"],
                             "analysis": [p.name for p in analysis]})
            except (OSError, ValueError, KeyError):
                continue
        return sorted(runs, key=lambda r: r["started_at"], reverse=True)

    def status(self) -> dict:
        with self.lock:
            return {"job": dict(self.job), "runs": self.inventory(), "root": str(self.root)}

    def update(self, message: str, percent: int, **values) -> None:
        with self.lock:
            self.job.update(message=message, percent=percent, **values)

    def start(self, action: str, payload: dict) -> str:
        """Validate and enqueue a task without blocking HTTP/UI polling."""
        from .dataset import load
        if action.startswith("live-"):
            return self.start_live(action, payload)
        if action not in ("small", "full", "collect", "evaluate", "analyze"):
            raise ValueError("Unknown action")
        with self.lock:
            if self.job["state"] == "running":
                raise ValueError("An experiment is already running. Wait for it to finish.")
            config_path = None
            if action in ("small", "full", "collect"):
                prefix = {"small": "small-demo", "full": "full-demo", "collect": "human-study"}[action]
                name = prefix + "-" + datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + secrets.token_hex(2)
                folder = self.run_path(name)
                if action == "collect":
                    config = read_json(self.root / "config/ollama.json")
                    for key in ("generator", "judge"):
                        value = str(payload.get(key, "")).strip()
                        if not value or len(value) > 100:
                            raise ValueError("Enter both generator and judge model names")
                        config[key]["model"] = value
                    config["retrieval"]["model"] = str(payload.get("embedding", "nomic-embed-text")).strip()
                    # The GUI accepts local Ollama only; no unexpected remote transmission.
                    address = str(payload.get("ollama_url", "http://localhost:11434")).rstrip("/")
                    url = urlparse(address)
                    if url.scheme != "http" or url.hostname not in ("localhost", "127.0.0.1") or url.username or url.password or url.path:
                        raise ValueError("Use a local Ollama address, such as http://localhost:11434")
                    config["ollama_url"] = address
                    load(self.root, config["question_limit"], require_review=True)
                else:
                    config = read_json(self.root / ("config/small.json" if action == "small" else "config/demo.json"))
                config_path = self.work / f"{name}.json"
                write_json(config_path, config)
            else:
                name = payload.get("run", "")
                folder = self.run_path(name)
                if not (folder / "manifest.json").is_file():
                    raise ValueError("Choose an existing collected experiment")
                if action == "analyze" and not (folder / "features.csv").exists():
                    raise ValueError("Score answers before importing ratings")
            ratings_text = None
            if action == "analyze":
                ratings_text = payload.get("csv")
                if not isinstance(ratings_text, str) or not ratings_text.strip():
                    raise ValueError("Choose the completed ratings CSV first")
                if len(ratings_text.encode()) > MAX_UPLOAD:
                    raise ValueError("Rating CSV exceeds the 10 MB limit")
            self.job = {"state": "running", "action": action, "run": name, "percent": 0,
                        "message": "Preparing experiment…", "started_at": now(), "error": None}
            worker = threading.Thread(target=self._worker, args=(action, folder, config_path, ratings_text), daemon=True)
            worker.start()
            return name

    def _worker(self, action: str, folder: Path, config: Path | None, ratings_text: str | None) -> None:
        try:
            from .experiment import collect, evaluate, report, simulate_labels
            if action in ("small", "full", "collect"):
                collect(self.root, config, folder,
                        progress=lambda message, current, total: self.update(f"{message}: {current} / {total}", int(current / total * (40 if action != "collect" else 95))))
            if action in ("small", "full", "evaluate"):
                base = 40 if action != "evaluate" else 0
                span = 40 if action != "evaluate" else 95
                evaluate(folder, progress=lambda message, current, total: self.update(f"{message}: {current} / {total}", base + int(current / total * span)))
            if action in ("small", "full", "analyze"):
                self.update("Calibrating models and preparing tables and figures…", 85)
                if action == "analyze":
                    ratings = self.work / f"ratings-{secrets.token_hex(8)}.csv"
                    ratings.write_text(ratings_text, encoding="utf-8")
                    destination = folder / ("analysis-human-" + datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + secrets.token_hex(2))
                else:
                    ratings = simulate_labels(folder)
                    destination = folder / "analysis"
                report(folder, ratings, destination)
            self.update("Complete. Your experiment and results are saved.", 100, state="complete", completed_at=now())
        except Exception as exc:
            log = self.work / ("error-" + datetime.now().strftime("%Y%m%d-%H%M%S") + ".txt")
            log.write_text(traceback.format_exc(), encoding="utf-8")
            self.update(str(exc), self.job.get("percent", 0), state="error", error=str(exc),
                        detail="The completed records were kept. Correct the issue and try a new experiment. Error details: " + str(log))

    # ------------------------------------------------------------- live study
    # The CivicActions + DeepSeek path. Nothing here runs a model on this
    # machine: answers and judgements are provider calls, run concurrently.
    LIVE_DIR = "data-civic"
    LIVE_CSV = "data/external/civicactions/questions.csv"
    LIVE_COMMIT = "b4f02535699245144704584e427086b3524f1c29"
    LIVE_DIRS = ("company-policies", "employee-benefits", "admin")

    def live_status(self) -> dict:
        """What the live study has in place: corpus, question set, gate, key."""
        folder = self.root / self.LIVE_DIR
        documents = questions = 0
        approved = total = 0
        commit = None
        try:
            documents_list = read_json(folder / "documents.json")
            documents = len(documents_list)
            commit = documents_list[0].get("version") if documents_list else None
        except (OSError, ValueError, KeyError):
            pass
        try:
            question_list = read_json(folder / "questions.json")
            questions = len(question_list)
            with (folder / "paraphrase_review.csv").open(encoding="utf-8-sig", newline="") as stream:
                reviews = list(csv.DictReader(stream))
            total = questions * 2
            for q in question_list:
                for variation in (1, 2):
                    people = {r["reviewer_id"].strip() for r in reviews
                              if r["question_id"] == q["question_id"] and r["variation"] == str(variation)
                              and r["meaning_preserved"] == "1" and r["reviewer_id"].strip()}
                    approved += len(people) >= 2
        except (OSError, ValueError, KeyError):
            pass
        model, concurrency = "deepseek-flash", 6
        try:
            config = read_json(self.root / "config/deepseek.json")
            model = config["generator"]["model"]
            concurrency = int(config.get("concurrency", 6))
        except (OSError, ValueError, KeyError):
            pass
        key = ("environment" if os.environ.get("DEEPSEEK_API_KEY")
               else "entered" if self._live_key else "missing")
        return {"dataset": self.LIVE_DIR, "documents": documents, "questions": questions,
                "approved": approved, "review_total": total, "commit": commit,
                "model": model, "concurrency": concurrency, "key": key,
                "csv": (self.root / self.LIVE_CSV).is_file()}

    def start_live(self, action: str, payload: dict) -> str:
        if action not in ("live-corpus", "live-questions", "live-run"):
            raise ValueError("Unknown action")
        with self.lock:
            if self.job["state"] == "running":
                raise ValueError("An experiment is already running. Wait for it to finish.")
            name = ""
            if action == "live-run":
                name = "civic-" + datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + secrets.token_hex(2)
                self.live_config(payload, name)
            self.job = {"state": "running", "action": action, "run": name, "percent": 0,
                        "message": "Preparing…", "started_at": now(), "error": None}
            threading.Thread(target=self._live_worker, args=(action, payload, name), daemon=True).start()
            return name

    def live_config(self, payload: dict, name: str) -> Path:
        """Freeze a live-run configuration from config/deepseek.json plus overrides."""
        config = read_json(self.root / "config/deepseek.json")
        model = str(payload.get("model") or config["generator"]["model"]).strip()
        if not re.fullmatch(r"[A-Za-z0-9._:-]{3,60}", model):
            raise ValueError("Enter a DeepSeek model name, for example deepseek-flash")
        limit = int(payload.get("limit") or 8)
        if not 8 <= limit <= 60:
            raise ValueError("Question count must be between 8 and 60")
        runs = int(payload.get("runs") or 2)
        if runs not in (2, 3):
            raise ValueError("Use 2 or 3 repeated runs per wording")
        concurrency = int(payload.get("concurrency") or config.get("concurrency", 6))
        if not 1 <= concurrency <= 16:
            raise ValueError("Parallel calls must be between 1 and 16")
        config.update(dataset_dir=self.LIVE_DIR, question_limit=limit, runs=runs, concurrency=concurrency)
        for section in ("generator", "judge"):
            config[section]["model"] = model
        key = str(payload.get("api_key") or "").strip()
        if key:
            if not 20 <= len(key) <= 200:
                raise ValueError("That does not look like an API key")
            os.environ["DEEPSEEK_API_KEY"] = key       # memory only: never written to disk
            self._live_key = True
        if not os.environ.get("DEEPSEEK_API_KEY"):
            raise ValueError("Paste the DeepSeek API key, or start the app with DEEPSEEK_API_KEY set")
        if not (self.root / self.LIVE_DIR / "documents.json").is_file() or not (self.root / self.LIVE_DIR / "questions.json").is_file():
            raise ValueError("Build the corpus and the question set first (buttons 1 and 2)")
        config_path = self.work / f"{name}.json"
        write_json(config_path, config)
        return config_path

    def _live_worker(self, action: str, payload: dict, name: str) -> None:
        try:
            if action == "live-corpus":
                from . import civic
                target = self.root / self.LIVE_DIR / "documents.json"
                if target.is_file() and payload.get("refetch"):
                    for path in (target, self.root / self.LIVE_DIR / "documents"):
                        if path.is_dir():
                            shutil.rmtree(path, ignore_errors=True)
                        elif path.exists():
                            path.unlink()
                if target.is_file():
                    existing = read_json(target)
                    commit = (existing[0].get("version") if existing else "") or self.LIVE_COMMIT
                    self.update(f"Corpus already in place: {len(existing)} documents at {commit[:7]}. "
                                f"Nothing to fetch.", 100, state="complete", completed_at=now())
                    return
                self.update("Fetching the pinned CivicActions corpus…", 10)
                summary = civic.build_dataset(self.root, self.LIVE_DIR, civic.DEFAULT_REPO, self.LIVE_COMMIT,
                                              list(self.LIVE_DIRS),
                                              warn=lambda message: print("warning:", message, file=sys.stderr))
                self.update(f"Corpus ready: {summary['documents']} documents at {self.LIVE_COMMIT[:7]}.", 100,
                            state="complete", completed_at=now())
            elif action == "live-questions":
                from .convert import convert
                self.update("Converting the question table…", 40)
                summary = convert(self.root / self.LIVE_CSV, self.root / self.LIVE_DIR, force=True)
                self.update(f"{summary['questions']} questions ready. {summary['review_slots_to_fill']} review slots to fill.",
                            100, state="complete", completed_at=now())
            else:
                from .experiment import collect, evaluate
                config = read_json(self.work / f"{name}.json")
                concurrency = int(config.get("concurrency", 6))
                bypass = bool(payload.get("bypass"))
                allow_unreviewed = bypass
                self.update("Generating answers…", 2)
                collect(self.root, self.work / f"{name}.json", self.run_path(name),
                        progress=lambda message, current, total: self.update(
                            f"{message}: {current} / {total}", 2 + int(current / max(total, 1) * 58)),
                        allow_unreviewed=allow_unreviewed, concurrency=concurrency)
                self.update("Scoring answers and comparing wordings…", 62)
                evaluate(self.run_path(name),
                         progress=lambda message, current, total: self.update(
                             f"{message}: {current} / {total}", 62 + int(current / max(total, 1) * 36)),
                         concurrency=concurrency)
                self.update("Answers and scores are ready. Export the rating sheet in step 3.", 100,
                            state="complete", completed_at=now())
        except Exception as exc:
            log = self.work / ("error-" + datetime.now().strftime("%Y%m%d-%H%M%S") + ".txt")
            log.write_text(traceback.format_exc(), encoding="utf-8")
            self.update(str(exc), self.job.get("percent", 0), state="error", error=str(exc),
                        detail="Error details: " + str(log))

    def review_dataset(self, name: str | None) -> Path:
        """The dataset whose paraphrases are being reviewed: the demo or the live corpus."""
        name = str(name or "data")
        if name not in ("data", self.LIVE_DIR):
            raise ValueError("Unknown dataset")
        folder = self.root / name
        if not (folder / "questions.json").is_file():
            raise ValueError(f"{name} has no question set yet")
        return folder

    def review_progress(self, dataset: str = "data") -> dict:
        folder = self.review_dataset(dataset)
        with (folder / "paraphrase_review.csv").open(encoding="utf-8-sig", newline="") as stream:
            reviews = list(csv.DictReader(stream))
        questions = read_json(folder / "questions.json")
        candidates = []
        for q in questions:
            for variation in (1, 2):
                matching = [r for r in reviews if r["question_id"] == q["question_id"] and r["variation"] == str(variation)]
                people = {r["reviewer_id"].strip() for r in matching if r["meaning_preserved"] == "1" and r["reviewer_id"].strip()}
                candidates.append({"question_id": q["question_id"], "variation": variation, "base": q["variations"][0],
                                   "paraphrase": q["variations"][variation], "approved": len(people) >= 2, "reviews": matching})
        return {"candidates": candidates, "approved": sum(c["approved"] for c in candidates),
                "total": len(candidates), "dataset": str(dataset)}

    def save_review(self, payload: dict) -> None:
        with self.lock:
            if self.job["state"] == "running":
                raise ValueError("Wait until the current experiment finishes before changing reviews")
            reviewer = str(payload.get("reviewer_id", "")).strip()
            if not reviewer or len(reviewer) > 100:
                raise ValueError("Enter your reviewer ID")
            question, variation = payload.get("question_id"), str(payload.get("variation"))
            decision = str(payload.get("decision"))
            if decision not in ("0", "1"):
                raise ValueError("Choose approve or reject")
            path = self.review_dataset(payload.get("dataset")) / "paraphrase_review.csv"
            with path.open(encoding="utf-8-sig", newline="") as stream:
                reader = csv.DictReader(stream)
                fields, rows = reader.fieldnames, list(reader)
            matching = [r for r in rows if r["question_id"] == question and r["variation"] == variation]
            if not matching:
                raise ValueError("Unknown paraphrase")
            own = next((r for r in matching if r["reviewer_id"].strip() == reviewer), None)
            slot = own or next((r for r in matching if not r["reviewer_id"].strip()), None)
            if slot is None:
                raise ValueError("Both reviewer slots are filled. Preserve these reviews and use a separately versioned review file for adjudication.")
            slot.update(reviewer_id=reviewer, meaning_preserved=decision, notes=str(payload.get("notes", ""))[:2000])
            backup = self.work / ("paraphrase-review-before-" + secrets.token_hex(8) + ".csv")
            backup.write_bytes(path.read_bytes())
            temporary = self.work / ("review-" + secrets.token_hex(8) + ".csv")
            with temporary.open("w", encoding="utf-8", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=fields)
                writer.writeheader(); writer.writerows(rows)
            os.replace(temporary, path)

    def details(self, name: str) -> dict:
        folder = self.run_path(name)
        result = {"manifest": read_json(folder / "manifest.json"), "name": name}
        analyses = sorted(p for p in folder.iterdir() if p.is_dir() and (p / "summary.csv").exists())
        result["analyses"] = [p.name for p in analyses]
        if analyses:
            selected = analyses[-1]
            with (selected / "summary.csv").open(encoding="utf-8", newline="") as stream:
                result["summary"] = list(csv.DictReader(stream))
            result["analysis_folder"] = selected.name
        if (folder / "responses.jsonl").exists():
            rows = read_jsonl(folder / "responses.jsonl")
            # Browser receives a bounded preview; all records remain downloadable.
            result["answers"] = [{k: row[k] for k in ("response_id", "question_id", "query", "answer", "category")}
                                 for row in rows[:540]]
            for preview, row in zip(result["answers"], rows):
                preview["retrieved_passages"] = row["retrieved_passages"]
        return result


class Handler(BaseHTTPRequestHandler):
    server: "Server"

    def log_message(self, *_args) -> None:
        pass

    def drain_request_body(self) -> None:
        """Consume an unread request body.

        A rejected POST that never reads its body makes Windows reset the
        connection, so the client sees a broken pipe instead of the 403 that was
        written. Reading the bytes first keeps the error legible.
        """
        try:
            length = int(self.headers.get("Content-Length", "0") or 0)
        except ValueError:
            length = 0
        if length > 0:
            try:
                self.rfile.read(min(length, 1_000_000))
            except OSError:
                pass

    def send(self, status: int, data: bytes, mime: str = "application/json", attachment: str | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'")
        if attachment:
            self.send_header("Content-Disposition", f'attachment; filename="{attachment}"')
        try:
            self.end_headers()
            self.wfile.write(data)
        except ConnectionError:
            # The tab was closed while the response was being written: there is
            # nobody left to answer, and it is not a fault of the server.
            self.close_connection = True

    def json(self, value: dict, status: int = 200) -> None:
        self.send(status, json.dumps(value, allow_nan=False).encode())

    def valid_host(self) -> bool:
        return self.headers.get("Host") in (f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}")

    def do_GET(self) -> None:
        if not self.valid_host():
            self.json({"error": "Invalid host"}, 403); return
        app = self.server.app
        parsed = urlparse(self.path)
        args = parse_qs(parsed.query)
        try:
            if parsed.path == "/":
                html = (Path(__file__).parent / "web/index.html").read_text(encoding="utf-8")
                self.send(200, html.replace("__TOKEN__", app.token).encode(), "text/html; charset=utf-8")
            elif parsed.path == "/app.js":
                self.send(200, (Path(__file__).parent / "web/app.js").read_bytes(), "text/javascript; charset=utf-8")
            elif parsed.path == "/api/status":
                self.json(app.status())
            elif parsed.path == "/api/dataset":
                self.json({"documents": read_json(app.root / "data/documents.json"),
                           "questions": read_json(app.root / "data/questions.json")})
            elif parsed.path == "/api/live":
                self.json(app.live_status())
            elif parsed.path == "/api/reviews":
                query = parse_qs(parsed.query)
                self.json(app.review_progress((query.get("dataset") or ["data"])[0]))
            elif parsed.path == "/api/run":
                self.json(app.details(args.get("name", [""])[0]))
            elif parsed.path == "/file":
                folder = app.run_path(args.get("run", [""])[0])
                relative = args.get("path", [""])[0]
                path = (folder / relative).resolve()
                if not path.is_relative_to(folder) or not path.is_file() or path.suffix not in (".csv", ".json", ".jsonl", ".xlsx", ".png", ".md"):
                    raise ValueError("File is unavailable")
                mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
                self.send(200, path.read_bytes(), mime, attachment=None if path.suffix == ".png" else path.name)
            elif parsed.path == "/favicon.ico":
                self.send(204, b"", "image/x-icon")
            else:
                self.json({"error": "Not found"}, 404)
        except (ValueError, KeyError, OSError) as exc:
            self.json({"error": str(exc)}, 400)

    def do_POST(self) -> None:
        origin = self.headers.get("Origin")
        allowed = (f"http://127.0.0.1:{self.server.server_port}", f"http://localhost:{self.server.server_port}")
        if not self.valid_host() or origin not in allowed or not secrets.compare_digest(self.headers.get("X-CCRI-Token", ""), self.server.app.token):
            self.drain_request_body()
            self.json({"error": "Invalid session. Reopen the application."}, 403); return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= MAX_UPLOAD + 1024 * 1024:
                raise ValueError("Request is empty or exceeds the upload limit")
            payload = json.loads(self.rfile.read(length))
            if not isinstance(payload, dict):
                raise ValueError("Request must be an object")
            if self.path == "/api/start":
                self.json({"run": self.server.app.start(payload.get("action"), payload)})
            elif self.path == "/api/review":
                self.server.app.save_review(payload)
                self.json({"saved": True})
            elif self.path == "/api/shutdown":
                if self.server.app.job["state"] == "running":
                    raise ValueError("Wait for the running experiment to finish before closing")
                self.json({"closed": True})
                threading.Thread(target=self.server.shutdown, daemon=True).start()
            else:
                self.json({"error": "Not found"}, 404)
        except (ValueError, OSError, KeyError, TypeError) as exc:
            self.json({"error": str(exc)}, 400)


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, app: Application, port: int = 0):
        self.app = app
        super().__init__(("127.0.0.1", port), Handler)

    def handle_error(self, request, client_address) -> None:
        """A browser that closes its tab mid-response is not a server error.

        On Windows the abort surfaces as ConnectionAbortedError after the
        response has been written, which otherwise prints a full traceback for
        an event as ordinary as closing the page.
        """
        if isinstance(sys.exc_info()[1], ConnectionError):
            return
        super().handle_error(request, client_address)


def main() -> None:
    parser = argparse.ArgumentParser(description="CCRI local graphical application")
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    root = args.root.resolve()
    app = Application(root)
    # Reuse this project's existing healthy GUI process on repeated double-clicks.
    session = app.work / "session.json"
    if session.exists():
        try:
            from urllib.request import urlopen
            old = read_json(session)
            if urlparse(old["url"]).hostname == "127.0.0.1":
                with urlopen(old["url"] + "api/status", timeout=2) as response:
                    status = json.load(response)
                if status.get("root") == str(root):
                    if not args.no_browser:
                        webbrowser.open(old["url"])
                    print(old["url"], flush=True)
                    return
        except Exception:
            pass
    server = Server(app, args.port)
    url = f"http://127.0.0.1:{server.server_port}/"
    write_json(session, {"url": url, "started_at": now(), "pid": os.getpid(), "python": sys.executable})
    print("CCRI GUI: " + url, flush=True)
    if not args.no_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
