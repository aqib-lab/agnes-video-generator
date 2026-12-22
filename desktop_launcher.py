"""Windows desktop launcher for the packaged Agnes Video Generator."""

from __future__ import annotations

import argparse
import os
import sys
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path


def _configure_user_data() -> None:
    """Keep mutable settings and generated files outside the install directory."""
    app_data = os.environ.get("LOCALAPPDATA")
    if not app_data:
        raise RuntimeError("Windows local application data directory is unavailable.")

    data_root = Path(app_data) / "AgnesVideoGenerator"
    config_dir = data_root / "config"
    working_dir = data_root / "working"
    config_dir.mkdir(parents=True, exist_ok=True)
    working_dir.mkdir(parents=True, exist_ok=True)

    os.environ["AGNES_CONFIG_DIR"] = str(config_dir)
    os.environ["AGNES_WORKING_DIR"] = str(working_dir)
    os.environ.setdefault("HOST", "127.0.0.1")
    os.environ.setdefault("PORT", "8765")


def _wait_for_server(server, thread: threading.Thread, url: str) -> bool:
    health_url = f"{url}/api/health"
    deadline = time.monotonic() + 90
    while time.monotonic() < deadline:
        if not thread.is_alive():
            return False
        try:
            with urllib.request.urlopen(health_url, timeout=2):
                return True
        except (OSError, urllib.error.URLError):
            time.sleep(0.5)
    server.should_exit = True
    return False


def main() -> int:
    parser = argparse.ArgumentParser(description="Start Agnes Video Generator")
    parser.add_argument(
        "--no-browser",
        action="store_true",
        help="Do not open a browser (used by installer smoke tests).",
    )
    args = parser.parse_args()

    try:
        _configure_user_data()
        import server as app_server
        import uvicorn

        settings = app_server._settings()
        url = f"http://127.0.0.1:{settings.port}"
        uvicorn_server = uvicorn.Server(
            uvicorn.Config(
                app_server.app,
                host="127.0.0.1",
                port=settings.port,
                log_level="info",
            )
        )
        thread = threading.Thread(target=uvicorn_server.run, daemon=True)
        thread.start()

        if not _wait_for_server(uvicorn_server, thread, url):
            raise RuntimeError(
                f"The local server did not start at {url}. "
                "Check whether the port is already in use."
            )

        print(f"Agnes Video Generator is ready: {url}")
        print("Your settings and generated files are stored in your Windows user profile.")
        if not args.no_browser:
            webbrowser.open(url)
        print("Leave this window open while using the app. Press Ctrl+C to stop it.")

        while thread.is_alive():
            thread.join(timeout=0.5)
    except KeyboardInterrupt:
        if "uvicorn_server" in locals():
            uvicorn_server.should_exit = True
            thread.join(timeout=20)
        return 0
    except Exception as exc:
        print(f"Could not start Agnes Video Generator: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
