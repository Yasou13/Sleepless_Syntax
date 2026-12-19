#!/usr/bin/env python3
"""Launch the Resilience Atlas Live Decision-Support Server.

Usage:
    python scripts/serve.py [--host 127.0.0.1] [--port 8080] [--preload]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import uvicorn

from resilience.server import _get_city, app


def main() -> None:
    parser = argparse.ArgumentParser(description="Resilience Atlas Live Server")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--preload", action="store_true", help="Preload Atlasova in memory at startup")
    args = parser.parse_args()

    if args.preload:
        try:
            _get_city("atlasova")
            print("[Resilience Atlas] Atlasova belleğe ön-yüklendi.")
        except Exception as exc:
            print(f"[Resilience Atlas] Ön-yükleme uyarısı: {exc}")

    print(f"\n  Resilience Atlas Canlı Karar Motoru -> http://{args.host}:{args.port}/\n")
    uvicorn.run(app, host=args.host, port=args.port, log_level="info")


if __name__ == "__main__":
    main()
