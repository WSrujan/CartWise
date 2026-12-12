"""Convenience launcher for CartWise (shows desktop & mobile LAN URLs)."""

from __future__ import annotations

import socket
import sys
from pathlib import Path

import uvicorn

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from cartwise.config import get_settings


def _local_lan_ip() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"


if __name__ == "__main__":
    cfg = get_settings()
    lan_ip = _local_lan_ip()
    print("=" * 56)
    print("  CartWise Price & Deal Tracker")
    print(f"  Desktop: http://localhost:{cfg.port}")
    print(f"  Mobile (same Wi-Fi): http://{lan_ip}:{cfg.port}")
    print("=" * 56)
    uvicorn.run("cartwise.app:app", host=cfg.host, port=cfg.port, reload=False)
