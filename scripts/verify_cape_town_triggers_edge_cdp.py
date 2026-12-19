"""Real Microsoft Edge (CDP) verification for ongoru.html <-> Cape Town #kuraklik triggers.

Verifies:
1. ongoru.html renders '#ongoru-ct-panel-link' pointing to 'panel.html?city=cape_town#kuraklik' with 0 overflow (1280/375).
2. Clicking the link navigates directly to Cape Town #kuraklik and renders '.ct-trigger-card' with OBSERVED, MODEL_ESTIMATE, SCENARIO badges.
3. Live V8 hardcode-catching mutation test on window.CapeTownTriggers.renderCapeTownTriggerCard.
4. Desktop (1280 px) and mobile (375 px) horizontal overflow checks (0 overflow) on Cape Town #kuraklik.
5. Atlasova #kuraklik and Manisa #kuraklik do NOT render '.ct-trigger-card' (isolation).
6. Graceful hiding when drought_triggers.json returns HTTP 404, with 0 JS exceptions.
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


def run_cape_town_edge_verification() -> dict:
    if not DEFAULT_EDGE.is_file():
        raise FileNotFoundError(f"Edge not found: {DEFAULT_EDGE}")

    state = {"block_triggers": False}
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
            if state["block_triggers"] and pathname.endswith("drought_triggers.json"):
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
    profile_dir = tempfile.mkdtemp(prefix="ct-trig-cdp-")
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

        # 1. ongoru.html at 1280px & 375px + one-click link to Cape Town #kuraklik
        cdp.send("Emulation.setDeviceMetricsOverride", {"width": 1280, "height": 900, "deviceScaleFactor": 1, "mobile": False})
        cdp.send("Page.navigate", {"url": f"http://127.0.0.1:{http_port}/ongoru.html"})
        cdp.wait("!!document.querySelector('#ongoru-ct-panel-link')")
        link_href = cdp.eval("document.querySelector('#ongoru-ct-panel-link').getAttribute('href')")
        assert link_href == "panel.html?city=cape_town#kuraklik", f"Unexpected href: {link_href}"
        ongoru_1280 = cdp.eval("({scrollWidth: document.documentElement.scrollWidth, innerWidth: window.innerWidth})")
        assert ongoru_1280["scrollWidth"] <= ongoru_1280["innerWidth"] + 1, f"ongoru desktop overflow: {ongoru_1280}"

        cdp.send("Emulation.setDeviceMetricsOverride", {"width": 375, "height": 812, "deviceScaleFactor": 2, "mobile": True})
        time.sleep(0.3)
        ongoru_375 = cdp.eval("({scrollWidth: document.documentElement.scrollWidth, innerWidth: window.innerWidth})")
        assert ongoru_375["scrollWidth"] <= ongoru_375["innerWidth"] + 1, f"ongoru mobile 375px overflow: {ongoru_375}"

        # 2. Click link -> navigate to Cape Town #kuraklik
        cdp.send("Emulation.setDeviceMetricsOverride", {"width": 1280, "height": 900, "deviceScaleFactor": 1, "mobile": False})
        cdp.eval("document.querySelector('#ongoru-ct-panel-link').click()")
        cdp.wait("!!document.querySelector('.ct-trigger-card')")
        ct_txt = cdp.eval("document.querySelector('.ct-trigger-card').innerText")
        assert "OBSERVED" in ct_txt and "MODEL_ESTIMATE" in ct_txt and "SCENARIO" in ct_txt
        ct_1280 = cdp.eval("({scrollWidth: document.documentElement.scrollWidth, innerWidth: window.innerWidth})")
        assert ct_1280["scrollWidth"] <= ct_1280["innerWidth"] + 1, f"Cape Town desktop overflow: {ct_1280}"

        # 3. Live V8 hardcode-catching mutation test
        real_doc = json.loads((WEB / "public/data/cape_town/drought_triggers.json").read_text(encoding="utf-8"))
        mut = copy.deepcopy(real_doc)
        mut["limitations"] = ["Mutasyon test sınırlaması."]
        mut["observed_status"]["latest_month"] = "2099-01"
        mut["observed_status"]["latest_fill_pct"] = 77.7
        mut["observed_status"]["current_tier_label"] = "Mutasyon Durum A"
        mut["forecast_summary"]["point_min_fill_pct"] = 55.5
        mut["forecast_summary"]["point_min_month"] = "2099-06"
        mut["forecast_summary"]["q10_min_fill_pct"] = 22.2
        mut["forecast_summary"]["q10_min_month"] = "2099-07"
        mut["trigger_tiers"] = [
            {
                "tier_id": "mut_t1",
                "level": 2,
                "label": "Mutasyon Seviye Q",
                "rule_text": "Doluluk < %88",
                "point_first_trigger_month": "2099-05",
                "q10_first_trigger_month": "2099-04",
                "action_package": ["Mutasyon eylem adımı 1"],
            }
        ]
        mut["monthly_timeline"] = [
            {
                "month": "2099-05",
                "point_fill_pct": 55.5,
                "lo_10_fill_pct": 22.2,
                "point_tier_label": "Mutasyon Seviye Q",
                "q10_tier_label": "Mutasyon Seviye Q",
            }
        ]
        mut_html = cdp.eval(f"window.CapeTownTriggers.renderCapeTownTriggerCard({json.dumps(mut)})")
        assert "Mutasyon Seviye Q" in mut_html and "77,7" in mut_html and "2099-05" in mut_html
        assert "47,9" not in mut_html and "2027-02" not in mut_html

        # 4. Mobile 375px on Cape Town #kuraklik
        cdp.send("Emulation.setDeviceMetricsOverride", {"width": 375, "height": 812, "deviceScaleFactor": 2, "mobile": True})
        time.sleep(0.3)
        ct_375 = cdp.eval("({scrollWidth: document.documentElement.scrollWidth, innerWidth: window.innerWidth})")
        assert ct_375["scrollWidth"] <= ct_375["innerWidth"] + 1, f"Cape Town mobile 375px overflow: {ct_375}"

        # 5. Isolation: Atlasova #kuraklik and Manisa #kuraklik must NOT show .ct-trigger-card
        cdp.send("Emulation.setDeviceMetricsOverride", {"width": 1280, "height": 900, "deviceScaleFactor": 1, "mobile": False})
        cdp.send("Page.navigate", {"url": f"http://127.0.0.1:{http_port}/panel.html?city=atlasova#kuraklik"})
        cdp.wait("!!document.querySelector('#dr-body')")
        time.sleep(0.3)
        atl_absent = cdp.eval("!document.querySelector('.ct-trigger-card')")
        assert atl_absent

        cdp.send("Page.navigate", {"url": f"http://127.0.0.1:{http_port}/panel.html?city=manisa_center#kuraklik"})
        cdp.wait("!!document.querySelector('#dr-body')")
        time.sleep(0.3)
        mns_absent = cdp.eval("!document.querySelector('.ct-trigger-card')")
        assert mns_absent

        # 6. Graceful hiding on HTTP 404
        state["block_triggers"] = True
        cdp.send("Page.navigate", {"url": f"http://127.0.0.1:{http_port}/panel.html?city=cape_town#kuraklik"})
        cdp.wait("!!document.querySelector('#page h2')")
        time.sleep(0.4)
        hidden_404 = cdp.eval("!document.querySelector('.ct-trigger-card')")
        assert hidden_404

        assert len(cdp.exceptions) == 0, f"JS exceptions: {cdp.exceptions}"
        return {
            "status": "PASS",
            "js_exceptions": len(cdp.exceptions),
            "ongoru_1280": ongoru_1280,
            "ongoru_375": ongoru_375,
            "cape_town_1280": ct_1280,
            "cape_town_375": ct_375,
            "link_navigation_verified": True,
            "hardcode_mutation_verified": True,
            "other_cities_isolated": atl_absent and mns_absent,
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
    print(json.dumps(run_cape_town_edge_verification(), ensure_ascii=False, indent=2))
