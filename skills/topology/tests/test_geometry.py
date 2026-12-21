"""Exercise the browser API against real SVG layout, without a web server."""
import html
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts/measure.js"
CHROME = os.getenv("CHROME_BIN") or shutil.which("chromium") or shutil.which("google-chrome")
if not CHROME:
    cache = Path.home() / "Library/Caches/ms-playwright"
    CHROME = max(cache.glob("chromium_headless_shell-*/*/chrome-headless-shell"), default=None)


@unittest.skipUnless(CHROME, "Set CHROME_BIN to run the SVG layout tests")
class GeometryTests(unittest.TestCase):
    def render(self, content, width=1440):
        page = f"""<!doctype html>
        <style>body {{margin:0}} div {{overflow:auto}} svg {{display:block}}</style>
        <div tabindex="0"><svg class="architecture-diagram" width="1200" height="600" viewBox="0 0 600 300">
        {content}
        </svg></div><pre></pre>
        <script>
        {SCRIPT.read_text()}().then(result => document.querySelector("pre").textContent = JSON.stringify(result))
        </script>"""
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "map.html"
            path.write_text(page)
            result = subprocess.run([
                CHROME, "--headless", "--disable-gpu", "--disable-background-networking",
                f"--user-data-dir={tmp}/profile", f"--window-size={width},800", "--dump-dom",
                "--virtual-time-budget=1000", path.as_uri(),
            ], capture_output=True, text=True, timeout=20, check=True)
            output = re.search("<pre>(.*?)</pre>", result.stdout)
            self.assertTrue(output and output[1], result.stderr[-500:])
            return json.loads(html.unescape(output[1]))

    def test_rendered_units_and_stroke_edges(self):
        result = self.render("""
        <rect id="r" data-region x="10" y="10" width="200" height="180" stroke="black" fill="none"/>
        <rect data-region x="243" y="10" width="100" height="180" stroke="black"/>
        <g data-node data-parent="r">
          <rect x="27" y="30" width="40" height="40"/>
          <text data-name x="29" y="46" font-size="7">API</text>
        </g>
        <g data-node data-parent="r"><rect id="card" x="87" y="30" width="40" height="40"/></g>
        <path data-to="card" d="M67 50H87" stroke="black" stroke-width=".75"/>
        <line data-to="r" x1="230" x2="214" y1="36" y2="36" stroke="black"
              stroke-width="1.25" vector-effect="non-scaling-stroke"/>
        <text data-link x="14" y="110" font-size="6">GET</text>
        """)
        checks = result["checks"]
        self.assertEqual(result["scale"], 2)
        self.assertEqual(result["pageOverflow"], 0)
        for name, value in {"regionGap": 64, "nodeGap": 40, "inset": 33, "names": 14,
                            "labels": 12, "stroke": 1.25, "endpointError": 0}.items():
            self.assertEqual(checks[name]["min"], value, result)
            self.assertEqual(checks[name]["failed"], 0)
        self.assertEqual(checks["stroke"]["max"], 1.5)
        self.assertEqual(result["directions"], [["card", 1, 0], ["r", -1, 0]])
        self.assertEqual(checks["linkBorder"], dict(total=2, measured=2, failed=1, min=7, intersections=0))

    def test_mobile_overflow_collisions_and_unknowns(self):
        result = self.render("""
        <rect data-region id="r" x="10" y="10" width="200" height="180" stroke="black"/>
        <text data-link x="9" y="110">GET</text>
        <text data-name x="9" y="110" font-size="6">API</text>
        <rect id="card" x="87" y="30" width="40" height="40"/>
        <path data-to="card" d="M67 50H84" stroke="black"/>
        <path data-to="missing" d="M67 80H90" stroke="black"/>
        <text transform="rotate(45)">rotation</text>
        <g id="duplicate"/><g id="duplicate"/>
        """, 375)
        checks = result["checks"]
        self.assertEqual(result["wrapperOverflow"], 1200 - result["viewport"][0])
        self.assertGreater(result["wrapperOverflow"], 0)
        self.assertEqual(result["pageOverflow"], 0)
        self.assertEqual(result["duplicateIds"], ["duplicate"])
        self.assertEqual(checks["linkBorder"]["intersections"], 1)
        self.assertEqual(checks["textOverlap"]["failed"], 1)
        self.assertIn("unchecked", checks["textOverlap"])
        self.assertIn("unchecked", checks["nodeGap"])
        self.assertEqual(checks["names"]["failed"], 1)
        self.assertEqual(checks["endpointError"]["failed"], 1)
        self.assertEqual(checks["endpointError"]["measured"], 1)
        self.assertIn("unchecked", checks["endpointError"])

    def test_transparent_content_cannot_pass_visual_checks(self):
        result = self.render("""
        <text data-name font-size="7" x="20" y="20">Visible</text>
        <g opacity="0"><text data-name font-size="7" x="90" y="20">Hidden</text></g>
        <path data-to="" d="M20 40H110" stroke="black" stroke-width=".75" opacity="0"/>
        """)
        checks = result["checks"]
        self.assertEqual(checks["names"]["total"], 2)
        self.assertEqual(checks["names"]["measured"], 1)
        self.assertIn("unchecked", checks["names"])
        self.assertEqual(checks["stroke"]["measured"], 0)
        self.assertIn("unchecked", checks["stroke"])
