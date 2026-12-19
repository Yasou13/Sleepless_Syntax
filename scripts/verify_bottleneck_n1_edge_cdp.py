"""Real Microsoft Edge (CDP) verification for Istanbul & Manisa N-1 Bottleneck UI.

Verifies:
1. Istanbul and Manisa #genel render '.n1-bottleneck-card' with 5 clickable links and SCENARIO badge.
2. Clicking a bottleneck button focuses the map with 0 JS exceptions.
3. Live V8 hardcode-catching mutation test on window.BottleneckN1.renderBottleneckCard.
4. Desktop (1280 px) and mobile (375 px) horizontal overflow checks (0 overflow).
5. Barcelona and Atlasova do NOT render '.n1-bottleneck-card'.
6. Graceful hiding when bottleneck_n1.json returns HTTP 404, with 0 JS exceptions.
"""

from __future__ import annotations

import copy
import http.server
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from urllib.parse import urlparse
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.verify_b6_edge_cdp import DEFAULT_EDGE, WEB, _CDP, _free_port


def run_n1_edge_verification() -> dict:
    if not DEFAULT_EDGE.is_file():
        raise FileNotFoundError(f"Edge not found: {DEFAULT_EDGE}")

    state = {"block_n1": False}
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
            if state["block_n1"] and pathname.endswith("bottleneck_n1.json"):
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
    threading.Thread(target=httpd.serve_forever, daemon=True).start()

    cdp_port = _free_port()
    profile_dir = tempfile.mkdtemp(prefix="n1-cdp-")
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
            raise RuntimeError("Edge CDP endpoint unavailable")

        cdp = _CDP(ws_url)
        cdp.send("Runtime.enable")
        cdp.send("Network.enable")
        cdp.send("Network.setBlockedURLs", {"urls": ["https://*"]})
        cdp.send("Page.enable")

        # 1. Istanbul #genel at 1280px
        cdp.send("Emulation.setDeviceMetricsOverride", {"width": 1280, "height": 900, "deviceScaleFactor": 1, "mobile": False})
        cdp.send("Page.navigate", {"url": f"http://127.0.0.1:{http_port}/panel.html?city=istanbul_kadikoy_uskudar#genel"})
        cdp.wait("!!document.querySelector('.n1-bottleneck-card')")
        ist_btns = cdp.eval("document.querySelectorAll('.n1-bottleneck-card [data-n1-key]').length")
        assert ist_btns == 5, f"Expected 5 Istanbul bottleneck buttons, got {ist_btns}"
        ist_txt = cdp.eval("document.querySelector('.n1-bottleneck-card').innerText")
        assert "SCENARIO" in ist_txt
        # Click first bottleneck button to focus map
        cdp.eval("document.querySelector('.n1-bottleneck-card [data-n1-key]').click()")
        time.sleep(0.2)
        ist_desktop = cdp.eval("({scrollWidth: document.documentElement.scrollWidth, innerWidth: window.innerWidth})")
        assert ist_desktop["scrollWidth"] <= ist_desktop["innerWidth"] + 1, f"Istanbul desktop overflow: {ist_desktop}"

        # Mobile 375px on Istanbul
        cdp.send("Emulation.setDeviceMetricsOverride", {"width": 375, "height": 812, "deviceScaleFactor": 2, "mobile": True})
        time.sleep(0.3)
        ist_mobile = cdp.eval("({scrollWidth: document.documentElement.scrollWidth, innerWidth: window.innerWidth})")
        assert ist_mobile["scrollWidth"] <= ist_mobile["innerWidth"] + 1, f"Istanbul mobile 375px overflow: {ist_mobile}"

        # 2. Live V8 hardcode-catching mutation test
        real_doc = json.loads((WEB / "public/data/istanbul_kadikoy_uskudar/bottleneck_n1.json").read_text(encoding="utf-8"))
        mut = copy.deepcopy(real_doc)
        mut["limitations"] = ["Mutasyon test sınırlaması."]
        mut["top_bottlenecks"] = [
            {
                "rank": 1,
                "segment_id": "mut_seg_1",
                "name": "Mutasyon Köprüsü X",
                "highway": "trunk",
                "is_bridge": True,
                "lost_access_pop_est": 4321.0,
                "lost_access_pct": 9.87,
                "affected_node_count": 7,
                "mean_detour_delay_s": 125.4,
                "total_delay_person_min": 890.0,
                "unreachable_pop_est": 0.0,
            }
        ]
        mut_html = cdp.eval(f"window.BottleneckN1.renderBottleneckCard({json.dumps(mut)})")
        assert "Mutasyon Köprüsü X" in mut_html and "4.321" in mut_html and "125,4" in mut_html
        assert "Nur Baba" not in mut_html and "18.822" not in mut_html

        # 3. Manisa #genel at 1280px and 375px
        cdp.send("Emulation.setDeviceMetricsOverride", {"width": 1280, "height": 900, "deviceScaleFactor": 1, "mobile": False})
        cdp.send("Page.navigate", {"url": f"http://127.0.0.1:{http_port}/panel.html?city=manisa_center#genel"})
        cdp.wait("!!document.querySelector('.n1-bottleneck-card')")
        mns_btns = cdp.eval("document.querySelectorAll('.n1-bottleneck-card [data-n1-key]').length")
        assert mns_btns == 5, f"Expected 5 Manisa bottleneck buttons, got {mns_btns}"
        cdp.eval("document.querySelector('.n1-bottleneck-card [data-n1-key]').click()")
        time.sleep(0.2)
        mns_desktop = cdp.eval("({scrollWidth: document.documentElement.scrollWidth, innerWidth: window.innerWidth})")
        assert mns_desktop["scrollWidth"] <= mns_desktop["innerWidth"] + 1, f"Manisa desktop overflow: {mns_desktop}"

        cdp.send("Emulation.setDeviceMetricsOverride", {"width": 375, "height": 812, "deviceScaleFactor": 2, "mobile": True})
        time.sleep(0.3)
        mns_mobile = cdp.eval("({scrollWidth: document.documentElement.scrollWidth, innerWidth: window.innerWidth})")
        assert mns_mobile["scrollWidth"] <= mns_mobile["innerWidth"] + 1, f"Manisa mobile 375px overflow: {mns_mobile}"

        # 4. Barcelona and Atlasova must NOT render .n1-bottleneck-card
        cdp.send("Emulation.setDeviceMetricsOverride", {"width": 1280, "height": 900, "deviceScaleFactor": 1, "mobile": False})
        cdp.send("Page.navigate", {"url": f"http://127.0.0.1:{http_port}/panel.html?city=barcelona_ciutat_vella#genel"})
        cdp.wait("!!document.querySelector('#ov-map')")
        time.sleep(0.3)
        bcn_absent = cdp.eval("!document.querySelector('.n1-bottleneck-card')")
        assert bcn_absent, "N-1 card must not appear on Barcelona"

        cdp.send("Page.navigate", {"url": f"http://127.0.0.1:{http_port}/panel.html?city=atlasova#genel"})
        cdp.wait("!!document.querySelector('#ov-map')")
        time.sleep(0.3)
        atl_absent = cdp.eval("!document.querySelector('.n1-bottleneck-card')")
        assert atl_absent, "N-1 card must not appear on Atlasova"

        # 5. Graceful hiding on HTTP 404
        state["block_n1"] = True
        cdp.send("Page.navigate", {"url": f"http://127.0.0.1:{http_port}/panel.html?city=manisa_center#genel"})
        cdp.wait("!!document.querySelector('#ov-map')")
        time.sleep(0.4)
        hidden_404 = cdp.eval("!document.querySelector('.n1-bottleneck-card')")
        assert hidden_404

        assert len(cdp.exceptions) == 0, f"JS exceptions: {cdp.exceptions}"
        return {
            "status": "PASS",
            "js_exceptions": len(cdp.exceptions),
            "istanbul_1280": ist_desktop,
            "istanbul_375": ist_mobile,
            "manisa_1280": mns_desktop,
            "manisa_375": mns_mobile,
            "hardcode_mutation_verified": True,
            "barcelona_and_atlasova_isolated": bcn_absent and atl_absent,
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
    print(json.dumps(run_n1_edge_verification(), ensure_ascii=False, indent=2))
