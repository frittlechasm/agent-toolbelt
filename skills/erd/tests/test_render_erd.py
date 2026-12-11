import contextlib
import importlib.util
import io
import json
import tempfile
import unittest
from pathlib import Path


SKILL_DIR = Path(__file__).resolve().parents[1]
SCRIPT_PATH = SKILL_DIR / "scripts" / "render_erd.py"

spec = importlib.util.spec_from_file_location("render_erd", SCRIPT_PATH)
render_erd = importlib.util.module_from_spec(spec)
assert spec.loader is not None
spec.loader.exec_module(render_erd)


def valid_model():
    return {
        "title": "Orders",
        "groups": [{"id": "core", "label": "Core"}],
        "tables": [
            {
                "id": "orders",
                "name": "orders",
                "group": "core",
                "columns": [
                    {"name": "tenant_id", "type": "uuid", "primaryKey": True},
                    {"name": "id", "type": "uuid", "primaryKey": True},
                ],
                "constraints": [
                    {
                        "kind": "primary-key",
                        "columns": ["tenant_id", "id"],
                        "text": "PRIMARY KEY (tenant_id, id)",
                    }
                ],
            },
            {
                "id": "items",
                "name": "order_items",
                "group": "core",
                "columns": [
                    {"name": "tenant_id", "type": "uuid", "nullable": False},
                    {"name": "order_id", "type": "uuid", "nullable": False},
                    {"name": "line_no", "type": "integer", "nullable": False},
                ],
            },
        ],
        "relationships": [
            {
                "id": "items_order",
                "from": {
                    "table": "items",
                    "columns": ["tenant_id", "order_id"],
                    "cardinality": "0..*",
                },
                "to": {
                    "table": "orders",
                    "columns": ["tenant_id", "id"],
                    "cardinality": "1",
                },
                "enforcement": "foreign-key",
                "onDelete": "CASCADE",
            }
        ],
    }


class RenderErdTests(unittest.TestCase):
    def test_rejects_invalid_composite_columns(self):
        for side, columns, error in (
            ("to", ["id"], "must have equal length"),
            ("from", ["tenant_id", "missing"], "unknown column items.missing"),
        ):
            model = valid_model()
            model["relationships"][0][side]["columns"] = columns
            with self.subTest(side=side), self.assertRaisesRegex(render_erd.ModelError, error):
                render_erd.validate_model(model)

    def test_rejects_referential_actions_on_logical_relationship(self):
        model = valid_model()
        model["relationships"][0]["enforcement"] = "logical"

        with self.assertRaisesRegex(
            render_erd.ModelError, "valid only for foreign-key"
        ):
            render_erd.validate_model(model)

    def test_rejects_foreign_key_target_without_candidate_key(self):
        model = valid_model()
        model["tables"][0]["columns"][0]["primaryKey"] = False
        model["tables"][0]["columns"][1]["primaryKey"] = False
        model["tables"][0]["constraints"] = []

        with self.assertRaisesRegex(
            render_erd.ModelError, "must match a declared primary or unique key"
        ):
            render_erd.validate_model(model)

    def test_export_escapes_script_tags_and_protects_existing_output(self):
        model = valid_model()
        model["subtitle"] = "Unsafe </script><script>alert(1)</script>"
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "schema.json"
            output = source.with_suffix(".html")
            source.write_text(json.dumps(model))
            args = [str(source), "--output", str(output)]
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(render_erd.main(args), 0)
            html = output.read_text()
            self.assertNotIn("Unsafe </script>", html)
            self.assertIn(r"Unsafe \u003c/script\u003e", html)

            output.write_text("existing diagram")
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(render_erd.main(args), 2)
            self.assertEqual(output.read_text(), "existing diagram")


if __name__ == "__main__":
    unittest.main()
