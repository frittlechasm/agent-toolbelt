"""Check rendered SVG endpoints after the diagram is zoomed and redrawn."""

import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

from test_render_erd import render_erd, valid_model


CHROME = os.getenv("CHROME_BIN") or shutil.which("chromium") or shutil.which("google-chrome")


@unittest.skipUnless(CHROME, "Set CHROME_BIN to run the ERD layout test")
class ErdBrowserTests(unittest.TestCase):
    def test_redraw_at_non_default_zoom(self):
        model = valid_model()
        model["groups"].append({"id": "detail", "label": "Detail"})
        model["tables"][1]["group"] = "detail"
        page = render_erd.render(render_erd.validate_model(model))
        probe = """
        <output id="error"></output>
        <script>
        const errors = [];
        for (const factor of [1.4, 0.6, 1]) {
          setZoom(factor);
          drawRelationships();
          const wire = document.querySelector('.wire');
          const start = wire.getPointAtLength(0).matrixTransform(wire.getScreenCTM());
          const card = document.querySelector('[data-table="items"]');
          const rows = [...card.querySelectorAll('.column')].slice(0, 2);
          const centers = rows.map(row => {
            const box = row.getBoundingClientRect();
            return box.top + box.height / 2;
          });
          errors.push(Math.abs(start.x - card.getBoundingClientRect().left),
                      Math.abs(start.y - (centers[0] + centers[1]) / 2),
                      Math.abs(zoomWrap.offsetWidth - canvas.getBoundingClientRect().width));
        }
        document.getElementById('search').value = 'line_no';
        applyFilter();
        const first = cardFor('items').getBoundingClientRect().left;
        errors.push(Math.abs(first - canvas.getBoundingClientRect().left - parseFloat(getComputedStyle(canvas).paddingLeft)));
        document.getElementById('error').textContent = Math.max(...errors);
        </script>
        """
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "erd.html"
            path.write_text(page.replace("</body>", probe + "</body>"))
            result = subprocess.run([
                CHROME, "--headless", "--disable-gpu", "--disable-background-networking",
                f"--user-data-dir={tmp}/profile", "--dump-dom", path.as_uri(),
            ], capture_output=True, text=True, timeout=20, check=True)
        error = re.search(r'<output id="error">([0-9.eE+-]+)</output>', result.stdout)
        self.assertIsNotNone(error, result.stderr)
        self.assertLessEqual(float(error[1]), 1)
