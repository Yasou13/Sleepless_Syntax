"""H08: dependency inventory of docs, logs, screenshots and scripts -> reports/final/ENVANTER.md.

Counts how many tracked text files mention each item. An item nobody mentions is only an archive
*candidate*; tests, experiment evidence and data generators are always kept. Nothing is deleted.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports" / "final" / "ENVANTER.md"
TEXT_EXT = {".py", ".js", ".cjs", ".html", ".md", ".css", ".yaml", ".yml", ".toml", ".json", ".txt"}
KEEP_PREFIX = ("tests/", "data/", "resilience/", "web/public/data/")
GENERATOR_HINTS = ("build_", "export_", "fetch_", "make_", "run_", "integrate_", "render_", "method_report",
                   "forecast_series", "acquire_", "new_city", "city_readiness", "serve")


def tracked() -> list[str]:
    out = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True).stdout
    return out.splitlines()


def main() -> int:
    files = tracked()
    texts = {}
    for f in files:
        p = ROOT / f
        if p.suffix in TEXT_EXT and p.stat().st_size < 2_000_000:
            try:
                texts[f] = p.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                pass
    groups = {
        "docs": [f for f in files if f.startswith("docs/") and f.endswith(".md")],
        "logs": [f for f in files if f.startswith("logs/")],
        "screens": [f for f in files if f.startswith("reports/screens/")],
        "scripts": [f for f in files if f.startswith("scripts/") and f.endswith(".py")],
    }
    lines = ["# Bağımlılık envanteri (H08)", "",
             "Her öğe için onu anan izlenen metin dosyası sayısı. Kimsenin anmadığı öğe yalnız **arşiv adayıdır**; "
             "hiçbir dosya silinmedi. Testler, deney kanıtları ve veri üreticileri korunur.", ""]
    for name, items in groups.items():
        lines += [f"## {name}", "", "| Öğe | Anan dosya | Öneri |", "|---|---:|---|"]
        for item in sorted(items):
            stem, base = Path(item).stem, Path(item).name
            refs = sum(1 for f, t in texts.items() if f != item and (base in t or (len(stem) > 6 and stem in t)))
            if item.startswith(KEEP_PREFIX) or (name == "scripts" and stem.startswith(GENERATOR_HINTS)):
                advice = "koru (test / veri üreticisi)"
            elif name == "screens" and "final/" in item:
                advice = "koru (final teslim kanıtı)"
            elif refs == 0:
                advice = "arşiv adayı (hiçbir dosya anmıyor)"
            else:
                advice = "koru"
            lines.append(f"| `{item}` | {refs} | {advice} |")
        lines.append("")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"[inventory] -> {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
