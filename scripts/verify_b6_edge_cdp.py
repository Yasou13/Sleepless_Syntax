"""Real Microsoft Edge (CDP) verification for Barcelona B6 multi-date UI (#sicak).

Uses pure Python standard library (HTTP server + minimal RFC6455 WebSocket client)
so it requires neither Node.js nor third-party browser drivers.
Verifies:
1. Dynamic rendering of 2025 Summer Satellite Stability card & badges (DEGRADED, OBSERVED, SCENARIO).
2. Hardcode-catching check via mutated fixture summary evaluated inside Edge V8 engine.
3. Uncomputed threshold/budget combination message without fabricated values.
4. Map layer switching to 'Kalıcı Isı Adası (2025 Yaz)' and preservation of all 5 legacy layers + OSM proxy.
5. Horizontal overflow checks at 1280 px (desktop) and 375 px (mobile).
6. Graceful hiding when multidate files return HTTP 404, with 0 JS exceptions.
"""

from __future__ import annotations

import base64
import copy
import hashlib
import http.server
import json
import os
from pathlib import Path
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
from urllib.parse import urlparse
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
DEFAULT_EDGE = Path(os.environ.get("EDGE_PATH", r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"))


class _MinimalWS:
    """Minimal RFC6455 text WebSocket client over stdlib socket for local CDP."""

    def __init__(self, ws_url: str, timeout: float = 15.0):
        u = urlparse(ws_url)
        host = u.hostname or "127.0.0.1"
        port = u.port or 80
        path = u.path + (f"?{u.query}" if u.query else "")
        self.sock = socket.create_connection((host, port), timeout=timeout)
        key = base64.b64encode(os.urandom(16)).decode("ascii")
        req = (
            f"GET {path} HTTP/1.1\r\n"
            f"Host: {host}:{port}\r\n"
            f"Upgrade: websocket\r\n"
            f"Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\n"
            f"Sec-WebSocket-Version: 13\r\n\r\n"
        )
        self.sock.sendall(req.encode("ascii"))
        buf = b""
        while b"\r\n\r\n" not in buf:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise RuntimeError("WebSocket handshake closed prematurely")
            buf += chunk
        header, rest = buf.split(b"\r\n\r\n", 1)
        if b"101" not in header.splitlines()[0]:
            raise RuntimeError(f"WebSocket handshake failed: {header!r}")
        self._buf = bytearray(rest)

    def send_text(self, text: str) -> None:
        data = text.encode("utf-8")
        mask = os.urandom(4)
        header = bytearray([0x81])
        n = len(data)
        if n < 126:
            header.append(0x80 | n)
        elif n < 65536:
            header.append(0x80 | 126)
            header.extend(struct.pack("!H", n))
        else:
            header.append(0x80 | 127)
            header.extend(struct.pack("!Q", n))
        header.extend(mask)
        masked = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
        self.sock.sendall(bytes(header) + masked)

    def _read_exact(self, n: int) -> bytes:
        while len(self._buf) < n:
            chunk = self.sock.recv(65536)
            if not chunk:
                raise RuntimeError("WebSocket closed")
            self._buf.extend(chunk)
        out = bytes(self._buf[:n])
        del self._buf[:n]
        return out

    def recv_text(self) -> str:
        while True:
            b1, b2 = self._read_exact(2)
            opcode = b1 & 0x0F
            length = b2 & 0x7F
            if length == 126:
                length = struct.unpack("!H", self._read_exact(2))[0]
            elif length == 127:
                length = struct.unpack("!Q", self._read_exact(8))[0]
            payload = self._read_exact(length)
            if opcode == 0x8:
                raise RuntimeError("WebSocket closed by peer")
            if opcode == 0x9:  # ping -> pong
                continue
            if opcode == 0x1:
                return payload.decode("utf-8")

    def close(self) -> None:
        try:
            self.sock.close()
        except OSError:
            pass


class _CDP:
    def __init__(self, ws_url: str):
        self.ws = _MinimalWS(ws_url)
        self.next_id = 0
        self.exceptions: list[str] = []

    def send(self, method: str, params: dict | None = None) -> dict:
        self.next_id += 1
        req_id = self.next_id
        self.ws.send_text(json.dumps({"id": req_id, "method": method, "params": params or {}}))
        while True:
            msg = json.loads(self.ws.recv_text())
            if msg.get("method") == "Runtime.exceptionThrown":
                self.exceptions.append(str(msg.get("params", {}).get("exceptionDetails", {}).get("text")))
            if msg.get("id") == req_id:
                if "error" in msg:
                    raise RuntimeError(f"CDP error for {method}: {msg['error']}")
                return msg.get("result", {})

    def eval(self, expr: str):
        res = self.send("Runtime.evaluate", {"expression": expr, "returnByValue": True, "awaitPromise": True})
        if "exceptionDetails" in res:
            raise RuntimeError(f"JS eval exception: {res['exceptionDetails']}")
        return res.get("result", {}).get("value")

    def wait(self, expr: str, timeout_s: float = 20.0) -> None:
        deadline = time.time() + timeout_s
        while time.time() < deadline:
            if self.eval(expr):
                return
            time.sleep(0.2)
        raise TimeoutError(f"Timed out waiting for: {expr}; exceptions={self.exceptions}")

    def close(self) -> None:
        self.ws.close()


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def run_verification() -> dict:
    if not DEFAULT_EDGE.is_file():
        raise FileNotFoundError(f"Edge not found: {DEFAULT_EDGE}")

    state = {"block_multidate": False}
    mime = {
        ".html": "text/html; charset=utf-8",
        ".js": "application/javascript; charset=utf-8",
        ".css": "text/css; charset=utf-8",
        ".json": "application/json; charset=utf-8",
        ".geojson": "application/json; charset=utf-8",
        ".png": "image/png",
    }

    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            pass

        def do_GET(self):
            pathname = urlparse(self.path).path.lstrip("/")
            if state["block_multidate"] and (
                pathname.endswith("multidate_summary.json") or pathname.endswith("multidate_composite.geojson")
            ):
                self.send_response(404)
                self.end_headers()
                return
            target = (WEB / pathname).resolve()
            if not str(target).startswith(str(WEB.resolve())) or not target.is_file():
                self.send_response(404)
                self.end_headers()
                return
            self.send_response(200)
            self.send_header("Content-Type", mime.get(target.suffix, "application/octet-stream"))
            self.end_headers()
            self.wfile.write(target.read_bytes())

    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    http_port = httpd.server_address[1]
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()

    cdp_port = _free_port()
    profile_dir = tempfile.mkdtemp(prefix="atlas-b6-cdp-")
    proc = subprocess.Popen(
        [
            str(DEFAULT_EDGE),
            "--headless=new",
            "--disable-gpu",
            "--no-first-run",
            "--no-default-browser-check",
            f"--user-data-dir={profile_dir}",
            f"--remote-debugging-port={cdp_port}",
            "about:blank",
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    cdp = None
    try:
        ws_url = None
        for _ in range(60):
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{cdp_port}/json/list", timeout=1.5) as resp:
                    tabs = json.loads(resp.read().decode("utf-8"))
                page_tab = next((t for t in tabs if t.get("type") == "page" and t.get("webSocketDebuggerUrl")), None)
                if page_tab:
                    ws_url = page_tab["webSocketDebuggerUrl"]
                    break
            except Exception:
                time.sleep(0.25)
        if not ws_url:
            raise RuntimeError("Edge CDP endpoint did not become ready")

        cdp = _CDP(ws_url)
        cdp.send("Runtime.enable")
        cdp.send("Network.enable")
        cdp.send("Network.setBlockedURLs", {"urls": ["https://*"]})
        cdp.send("Page.enable")

        def select(sel: str, val: str):
            cdp.eval(
                f"(()=>{{const e=document.querySelector({json.dumps(sel)});"
                f"e.value={json.dumps(val)};e.dispatchEvent(new Event('change'));return true;}})()"
            )

        # 1. Desktop 1280px check
        cdp.send("Emulation.setDeviceMetricsOverride", {"width": 1280, "height": 900, "deviceScaleFactor": 1, "mobile": False})
        cdp.send("Page.navigate", {"url": f"http://127.0.0.1:{http_port}/panel.html?city=barcelona_ciutat_vella&case=registry&budget=5&threshold=5#sicak"})
        cdp.wait("!!document.querySelector('#reg-multidate .b6-multidate-card')")

        card_5_5 = cdp.eval("document.querySelector('#reg-multidate').innerText")
        assert "OBSERVED" in card_5_5 and "SCENARIO" in card_5_5 and "DEGRADED" in card_5_5
        assert "uydu sahnesine duyarsızlığını gösterir" in card_5_5
        brief_text = cdp.eval("document.querySelector('#panel-forecast-brief')?.innerText || ''")
        assert "+1.976 kişi" in brief_text and "12.979" not in brief_text, f"Unexpected forecast brief text: {brief_text}"
        desktop_ov = cdp.eval("({scrollWidth: document.documentElement.scrollWidth, innerWidth: window.innerWidth})")
        assert desktop_ov["scrollWidth"] <= desktop_ov["innerWidth"] + 1, f"Desktop overflow: {desktop_ov}"

        # 2. Hardcode-catching test directly inside Edge V8 engine
        real_summary = json.loads(
            (WEB / "public/data/barcelona_ciutat_vella/scenarios/heat/registry/multidate_summary.json").read_text(encoding="utf-8")
        )
        mutated = copy.deepcopy(real_summary)
        mutated["scene_summary"]["eligible_scene_count"] = 7
        mutated["scene_summary"]["total_stac_items"] = 13
        mutated["scene_summary"]["eligible_date_range"] = ["2025-07-02T10:30:00Z", "2025-08-19T10:30:00Z"]
        mutated["composite_summary"]["total_cells"] = 200
        mutated["composite_summary"]["valid_both_cells"] = 190
        mutated["composite_summary"]["persistent_heat_island_cells"] = 42
        mutated["composite_summary"]["lst_median_c_stats"]["median"] = 31.4
        mutated["persistence_definition"] = {
            "min_valid_scenes": 5,
            "persistence_ratio_threshold": 0.6,
            "high_priority_weight_threshold": 1.7,
        }
        s55 = next(s for s in mutated["stability"]["by_setting"] if s["threshold_min"] == 5 and s["budget_units"] == 5)
        s55["scene_count"] = 7
        s55["unique_candidate_sets_count"] = 3
        s55["pairwise_jaccard"] = {"mean": 0.42, "min": 0.2, "max": 0.8}
        s55["vs_composite"]["exact_match_count"] = 3
        s55["candidate_stability"] = [
            {"facility_id": "syn_1", "name": "Sentetik Meydan Alpha", "selection_count": 5, "total_scenes": 7, "selection_rate": 5 / 7}
        ]
        mut_html = cdp.eval(
            f"window.BarcelonaMultidate.renderMultidateStabilityCard({json.dumps(mutated)}, {{thresholdMin: 5, budgetUnits: 5}})"
        )
        assert "7 / 13" in mut_html and "42 hücre" in mut_html and "Sentetik Meydan Alpha" in mut_html
        assert "en az 5 geçerli sahne" in mut_html
        assert "118 hücre" not in mut_html

        # 3. Uncomputed combination (15 min, budget 1)
        select("#reg-threshold", "15")
        select("#reg-budget", "1")
        card_15_1 = cdp.eval("document.querySelector('#reg-multidate').innerText")
        assert "Bu kombinasyon hesaplanmadı" in card_15_1

        # 4. Layer switching: Persistent Heat Island + all 5 legacy layers + OSM proxy
        select("#reg-threshold", "5")
        select("#reg-budget", "3")
        select("#reg-layer", "persistent_heat_island")
        assert cdp.eval("!!document.querySelector('#reg-after svg, #reg-after canvas')")
        assert "kalıcı ısı adası" in cdp.eval("document.querySelector('#reg-scale').innerText")
        for lyr in ("lst_c", "ndvi", "population", "heat_weight", "access"):
            select("#reg-layer", lyr)
            assert cdp.eval("!!document.querySelector('#reg-after svg, #reg-after canvas')")
        select("#reg-basis", "osm_proxy")
        assert len(cdp.eval("document.querySelector('#reg-kpis').innerText")) > 0

        # 5. Mobile 375px check
        cdp.send("Emulation.setDeviceMetricsOverride", {"width": 375, "height": 812, "deviceScaleFactor": 2, "mobile": True})
        time.sleep(0.3)
        mobile_ov = cdp.eval("({scrollWidth: document.documentElement.scrollWidth, innerWidth: window.innerWidth})")
        assert mobile_ov["scrollWidth"] <= mobile_ov["innerWidth"] + 1, f"Mobile 375px overflow: {mobile_ov}"

        # 6. Graceful 404 degradation when multidate files are missing
        state["block_multidate"] = True
        cdp.send("Emulation.setDeviceMetricsOverride", {"width": 1280, "height": 900, "deviceScaleFactor": 1, "mobile": False})
        cdp.send("Page.navigate", {"url": f"http://127.0.0.1:{http_port}/panel.html?city=barcelona_ciutat_vella&case=registry&budget=5&threshold=5#sicak"})
        cdp.wait("!!document.querySelector('#reg-kpis .card')")
        time.sleep(0.3)
        hidden_404 = cdp.eval("document.querySelector('#reg-multidate').hidden === true")
        opt_absent_404 = cdp.eval("!document.querySelector('#reg-layer option[value=persistent_heat_island]')")
        assert hidden_404 and opt_absent_404

        assert len(cdp.exceptions) == 0, f"JS exceptions: {cdp.exceptions}"
        return {
            "status": "PASS",
            "js_exceptions": len(cdp.exceptions),
            "desktop_1280": desktop_ov,
            "mobile_375": mobile_ov,
            "hardcode_mutation_verified": True,
            "uncomputed_setting_verified": True,
            "layers_and_proxy_verified": True,
            "graceful_404_hidden": hidden_404,
        }
    finally:
        if cdp:
            cdp.close()
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except Exception:
            proc.kill()
        httpd.shutdown()
        shutil.rmtree(profile_dir, ignore_errors=True)


if __name__ == "__main__":
    result = run_verification()
    print(json.dumps(result, ensure_ascii=False, indent=2))
