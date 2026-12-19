"""Real Microsoft Edge (CDP) verification for Atlasova SYNTHETIC Compound Hazard UI.

Verifies:
1. Atlasova #genel and #eylem display '.atl-compound-card' with SYNTHETIC and SCENARIO badges.
2. Live V8 hardcode-catching mutation test on window.AtlasovaCompound.renderAtlasovaCompoundCard.
3. Desktop (1280 px) and mobile (375 px) horizontal overflow checks (0 overflow).
4. Barcelona #genel and #eylem do NOT render '.atl-compound-card' (real-city isolation).
5. Graceful hiding when compound_hazard.json returns HTTP 404, with 0 JS exceptions.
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


def run_atlasova_compound_edge_verification() -> dict:
    if not DEFAULT_EDGE.is_file():
        raise FileNotFoundError(f"Edge not found: {DEFAULT_EDGE}")

    state = {"block_compound": False}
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
            if state["block_compound"] and pathname.endswith("compound_hazard.json"):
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
    profile_dir = tempfile.mkdtemp(prefix="atlas-cmp-cdp-")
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

        # 1. Atlasova #genel at 1280px
        cdp.send("Emulation.setDeviceMetricsOverride", {"width": 1280, "height": 900, "deviceScaleFactor": 1, "mobile": False})
        cdp.send("Page.navigate", {"url": f"http://127.0.0.1:{http_port}/panel.html?city=atlasova#genel"})
        cdp.wait("!!document.querySelector('.atl-compound-card')")
        genel_txt = cdp.eval("document.querySelector('.atl-compound-card').innerText")
        assert "SYNTHETIC" in genel_txt and "SCENARIO" in genel_txt
        desktop_ov = cdp.eval("({scrollWidth: document.documentElement.scrollWidth, innerWidth: window.innerWidth})")
        assert desktop_ov["scrollWidth"] <= desktop_ov["innerWidth"] + 1, f"Desktop overflow: {desktop_ov}"

        # 2. Live V8 hardcode-catching mutation test
        real_doc = json.loads((WEB / "public/data/atlasova/compound_hazard.json").read_text(encoding="utf-8"))
        mut = copy.deepcopy(real_doc)
        mut["limitations"] = ["Sentetik mutasyon sınırlaması."]
        mut["scenarios"] = [
            {
                "scenario_id": "mut_cmp_1",
                "group": "road_disruption_plus_heat",
                "title": "Mutasyon Bileşik Test Z",
                "subtitle": "Özel alt başlık",
                "kind": "SCENARIO",
                "source_kinds": ["SCENARIO", "SYNTHETIC"],
                "summary_note": "Özel özet notu.",
                "result": {
                    "single_hazard": {"accessible_pop_est": 7777.0, "served_pop_est": 3333.0, "overflow_pop_est": 4444.0},
                    "compound_hazard": {
                        "accessible_pop_est": 5555.0,
                        "served_pop_est": 2222.0,
                        "overflow_pop_est": 1111.0,
                        "top_bottlenecks": [
                            {
                                "facility_id": "mut_f1",
                                "name": "Sentetik Darboğaz Merkezi W",
                                "effective_capacity": 500.0,
                                "assigned_pop_est": 611.0,
                                "overflow_pop_est": 111.0,
                                "utilization_ratio": 1.22,
                            }
                        ],
                    },
                    "compound_penalty": {
                        "additional_access_loss_pop_est": 2222.0,
                        "additional_total_unserved_pop_est": 1111.0,
                    },
                },
            }
        ]
        mut_html = cdp.eval(f"window.AtlasovaCompound.renderAtlasovaCompoundCard({json.dumps(mut)})")
        assert "Mutasyon Bileşik Test Z" in mut_html and "Sentetik Darboğaz Merkezi W" in mut_html and "7.777" in mut_html
        assert "8.104" not in mut_html and "Nehir Ovası" not in mut_html

        # 3. Mobile 375px overflow check on Atlasova #genel
        cdp.send("Emulation.setDeviceMetricsOverride", {"width": 375, "height": 812, "deviceScaleFactor": 2, "mobile": True})
        time.sleep(0.3)
        mobile_ov = cdp.eval("({scrollWidth: document.documentElement.scrollWidth, innerWidth: window.innerWidth})")
        assert mobile_ov["scrollWidth"] <= mobile_ov["innerWidth"] + 1, f"Mobile 375px overflow: {mobile_ov}"

        # 4. Atlasova #eylem also renders .atl-compound-card
        cdp.send("Emulation.setDeviceMetricsOverride", {"width": 1280, "height": 900, "deviceScaleFactor": 1, "mobile": False})
        cdp.send("Page.navigate", {"url": f"http://127.0.0.1:{http_port}/panel.html?city=atlasova#eylem"})
        cdp.wait("!!document.querySelector('.atl-compound-card')")

        # 5. Barcelona #genel and #eylem must NOT render .atl-compound-card
        cdp.send("Page.navigate", {"url": f"http://127.0.0.1:{http_port}/panel.html?city=barcelona_ciutat_vella#genel"})
        cdp.wait("!!document.querySelector('#ov-map')")
        time.sleep(0.3)
        bcn_genel_absent = cdp.eval("!document.querySelector('.atl-compound-card')")
        assert bcn_genel_absent, "Compound card must not appear on Barcelona #genel"

        cdp.send("Page.navigate", {"url": f"http://127.0.0.1:{http_port}/panel.html?city=barcelona_ciutat_vella#eylem"})
        cdp.wait("!!document.querySelector('#act-body')")
        time.sleep(0.3)
        bcn_eylem_absent = cdp.eval("!document.querySelector('.atl-compound-card')")
        assert bcn_eylem_absent, "Compound card must not appear on Barcelona #eylem"

        # 6. Graceful hiding on HTTP 404
        state["block_compound"] = True
        cdp.send("Page.navigate", {"url": f"http://127.0.0.1:{http_port}/panel.html?city=atlasova#genel"})
        cdp.wait("!!document.querySelector('#ov-map')")
        time.sleep(0.4)
        hidden_404 = cdp.eval("!document.querySelector('.atl-compound-card')")
        assert hidden_404

        assert len(cdp.exceptions) == 0, f"JS exceptions: {cdp.exceptions}"
        return {
            "status": "PASS",
            "js_exceptions": len(cdp.exceptions),
            "desktop_1280": desktop_ov,
            "mobile_375": mobile_ov,
            "hardcode_mutation_verified": True,
            "barcelona_isolated": bcn_genel_absent and bcn_eylem_absent,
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
    print(json.dumps(run_atlasova_compound_edge_verification(), ensure_ascii=False, indent=2))
