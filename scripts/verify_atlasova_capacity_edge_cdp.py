"""Real Microsoft Edge (CDP) verification for Atlasova SYNTHETIC defined-capacity UI.

Verifies:
1. Atlasova #sicak and #kuraklik display '.atl-capacity-card' with SYNTHETIC badge.
2. Live V8 hardcode-catching mutation test on window.AtlasovaCapacity.renderAtlasovaCapacityCard.
3. Desktop (1280 px) and mobile (375 px) horizontal overflow checks (0 overflow).
4. Barcelona #sicak does NOT render '.atl-capacity-card' (real-city data honesty preserved).
5. Graceful hiding when capacity_analysis.json returns HTTP 404, with 0 JS exceptions.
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


def run_atlasova_edge_verification() -> dict:
    if not DEFAULT_EDGE.is_file():
        raise FileNotFoundError(f"Edge not found: {DEFAULT_EDGE}")

    state = {"block_capacity": False}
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
            if state["block_capacity"] and pathname.endswith("capacity_analysis.json"):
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
    profile_dir = tempfile.mkdtemp(prefix="atlas-cap-cdp-")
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

        # 1. Atlasova #sicak at 1280px
        cdp.send("Emulation.setDeviceMetricsOverride", {"width": 1280, "height": 900, "deviceScaleFactor": 1, "mobile": False})
        cdp.send("Page.navigate", {"url": f"http://127.0.0.1:{http_port}/panel.html?city=atlasova#sicak"})
        cdp.wait("!!document.querySelector('.atl-capacity-card[data-service=heat]')")
        heat_txt = cdp.eval("document.querySelector('.atl-capacity-card[data-service=heat]').innerText")
        assert "SYNTHETIC" in heat_txt
        desktop_ov = cdp.eval("({scrollWidth: document.documentElement.scrollWidth, innerWidth: window.innerWidth})")
        assert desktop_ov["scrollWidth"] <= desktop_ov["innerWidth"] + 1, f"Desktop overflow: {desktop_ov}"

        # 2. Live V8 hardcode-catching mutation check
        real_doc = json.loads((WEB / "public/data/atlasova/capacity_analysis.json").read_text(encoding="utf-8"))
        mut = copy.deepcopy(real_doc)
        mut["services"]["heat"]["baseline"]["scales"] = [
            {
                "scale_multiplier": 1.0,
                "label": "Test Ölçek %100",
                "is_uncapacitated": False,
                "total_defined_capacity": 999.0,
                "served_pop_est": 888.0,
                "overflow_pop_est": 111.0,
                "served_coverage_all_core": 0.444,
                "facilities": [],
            }
        ]
        mut["services"]["heat"]["plan"]["scales"] = [
            {
                "scale_multiplier": 1.0,
                "label": "Test Ölçek %100",
                "is_uncapacitated": False,
                "total_defined_capacity": 1555.0,
                "served_pop_est": 1444.0,
                "overflow_pop_est": 55.0,
                "facilities": [
                    {
                        "facility_id": "syn_f1",
                        "name": "Sentetik Atlasova Tesis Q",
                        "is_added_candidate": True,
                        "effective_capacity": 750.0,
                        "assigned_pop_est": 805.0,
                        "overflow_pop_est": 55.0,
                        "utilization_ratio": 1.07,
                    }
                ],
            }
        ]
        mut["services"]["heat"]["comparison_vs_baseline"] = [
            {
                "scale_multiplier": 1.0,
                "plan_total_capacity": 1555.0,
                "plan_served_pop_est": 1444.0,
                "served_gain_pop_est": 556.0,
                "plan_overflow_pop_est": 55.0,
            }
        ]
        mut_html = cdp.eval(f"window.AtlasovaCapacity.renderAtlasovaCapacityCard({json.dumps(mut)}, 'heat')")
        assert "Test Ölçek %100" in mut_html and "Sentetik Atlasova Tesis Q" in mut_html and "1.444" in mut_html
        assert "Yeni Yaka Parkı" not in mut_html and "3.800" not in mut_html

        # 3. Mobile 375px overflow check on Atlasova #sicak
        cdp.send("Emulation.setDeviceMetricsOverride", {"width": 375, "height": 812, "deviceScaleFactor": 2, "mobile": True})
        time.sleep(0.3)
        mobile_ov = cdp.eval("({scrollWidth: document.documentElement.scrollWidth, innerWidth: window.innerWidth})")
        assert mobile_ov["scrollWidth"] <= mobile_ov["innerWidth"] + 1, f"Mobile 375px overflow: {mobile_ov}"

        # 4. Atlasova #kuraklik shows drought capacity card
        cdp.send("Emulation.setDeviceMetricsOverride", {"width": 1280, "height": 900, "deviceScaleFactor": 1, "mobile": False})
        cdp.send("Page.navigate", {"url": f"http://127.0.0.1:{http_port}/panel.html?city=atlasova#kuraklik"})
        cdp.wait("!!document.querySelector('.atl-capacity-card[data-service=drought]')")

        # 5. Barcelona #sicak must NOT show .atl-capacity-card
        cdp.send("Page.navigate", {"url": f"http://127.0.0.1:{http_port}/panel.html?city=barcelona_ciutat_vella&case=registry&budget=5&threshold=5#sicak"})
        cdp.wait("!!document.querySelector('#reg-kpis .card')")
        time.sleep(0.3)
        bcn_absent = cdp.eval("!document.querySelector('.atl-capacity-card')")
        assert bcn_absent, "Atlasova capacity card must not appear on Barcelona"

        # 6. Graceful hiding on 404
        state["block_capacity"] = True
        cdp.send("Page.navigate", {"url": f"http://127.0.0.1:{http_port}/panel.html?city=atlasova#sicak"})
        cdp.wait("!!document.querySelector('#heat-body')")
        time.sleep(0.4)
        hidden_404 = cdp.eval("!document.querySelector('.atl-capacity-card')")
        assert hidden_404

        assert len(cdp.exceptions) == 0, f"JS exceptions: {cdp.exceptions}"
        return {
            "status": "PASS",
            "js_exceptions": len(cdp.exceptions),
            "desktop_1280": desktop_ov,
            "mobile_375": mobile_ov,
            "hardcode_mutation_verified": True,
            "barcelona_isolated": bcn_absent,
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
    print(json.dumps(run_atlasova_edge_verification(), ensure_ascii=False, indent=2))
