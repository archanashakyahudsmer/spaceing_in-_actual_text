from __future__ import annotations

import os
import sys
import threading
import time
import webbrowser
from pathlib import Path

import uvicorn


def resource_path(relative: str) -> Path:
    """Resolve files both in source mode and inside a PyInstaller bundle."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / relative


def main() -> None:
    host = "127.0.0.1"
    port = int(os.environ.get("SPAN_NORMALIZER_PORT", "8765"))
    url = f"http://{host}:{port}"

    def open_browser() -> None:
        time.sleep(1.4)
        webbrowser.open(url)

    threading.Thread(target=open_browser, daemon=True).start()

    # Import after PyInstaller has initialized its bundled resources.
    from backend.app import app

    print("Span Space Normalizer is starting.")
    print(f"Open this address if the browser does not open: {url}")
    print("Close this window to stop the application.")

    uvicorn.run(app, host=host, port=port, log_level="info")


if __name__ == "__main__":
    main()
