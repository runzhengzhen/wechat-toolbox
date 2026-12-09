import hashlib
import contextlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from tools.editorial_workspace import (
    csv_safe, evidence_digest, instant, main, normalize, output_path,
    read_review, reading_page, select,
)


def message(number, body, chat="demo-editorial", **extra):
    row = {"chat_id": chat, "type": 1, "content": body,
           "time": f"2026-01-01T10:{number:02d}:00+08:00", "row_id": number}
    row.update(extra)
    return normalize(row, f"M{number}", "F001", number, None)


class EditorialTests(unittest.TestCase):
    def test_context_does_not_cross_chats_or_date_bounds(self):
        rows = [message(0, "before"), message(1, "约稿"), message(2, "other", chat="unrelated"),
                message(3, "after"), message(4, "outside")]
        selected, _, counts = select(rows, ["约稿"], start=instant("2026-01-01T10:01"),
                                     end=instant("2026-01-01T10:04"), context=5)
        self.assertEqual([r["id"] for r in selected], ["M1", "M3"])
        self.assertEqual(counts["matched_records"], 1)

    def test_identical_text_retains_distinct_evidence(self):
        selected, candidates, _ = select([message(1, "修改"), message(2, "修改")], ["修改"])
        self.assertEqual(len(selected), 2)
        self.assertEqual(len({c["evidence_id"] for c in candidates}), 2)

    def test_forward_and_quote_attribution(self):
        xml = ('<msg><appmsg><type>19</type><title>资料</title>'
               '<refermsg><displayname>示例编辑</displayname><content>配图</content></refermsg>'
               '<recorditem><![CDATA[<recordinfo><datalist><dataitem>'
               '<sourcename>示例作者</sourcename><datadesc>修改标题</datadesc>'
               '</dataitem></datalist></recordinfo>]]></recorditem></appmsg></msg>')
        row = message(1, xml, type=49, sender_name="示例转发者")
        self.assertEqual(row["speaker"], "示例转发者")
        self.assertEqual([r["speaker"] for r in row["children"]], ["示例编辑", "示例作者"])
        _, candidates, _ = select([row], ["修改"], context=0)
        self.assertEqual(candidates[0]["evidence_id"], "M1.2")
        self.assertEqual(candidates[0]["speaker"], "示例作者")

    def test_incomplete_xml_and_media_are_reported(self):
        for raw in ("<msg>", '<!DOCTYPE msg [<!ENTITY a "x">]><msg>&a;</msg>', "摘要"):
            row = message(1, raw, type=49)
            self.assertTrue(row["gaps"])
        row = message(1, "not OCR text", type=3)
        self.assertNotIn("not OCR text", row["body"])
        self.assertTrue(row["gaps"])

    def test_unknown_sender_and_time_are_not_inferred(self):
        row = message(1, "约稿", time="invalid")
        self.assertEqual(row["speaker"], "未知发送者")
        self.assertIsNone(row["time"])
        selected, _, counts = select([row], ["约稿"], start=instant("2026-01-01"))
        self.assertEqual(selected, [])
        self.assertEqual(counts["unknown_time_excluded"], 1)

    def test_legacy_input_requires_explicit_chat(self):
        row = {"local_type": 1, "message_content": "约稿", "speaker": "示例作者", "_rid": 9}
        with self.assertRaises(ValueError):
            normalize(row, "M1", "F1", 0, None)
        converted = normalize(row, "M1", "F1", 0, "demo-editorial")
        self.assertEqual(converted["source_ref"]["row_id"], 9)

    def test_html_and_spreadsheet_injection(self):
        row = dict(message(1, '<script>alert(1)</script> javascript:evil'), match=True)
        page = reading_page({"evidence": [row]})
        self.assertNotIn("<script>", page)
        self.assertIn("&lt;script&gt;", page)
        self.assertNotIn('href="javascript:', page)
        self.assertTrue(csv_safe("  =1+1").startswith("'"))
        self.assertTrue(csv_safe("\tcommand").startswith("'"))

    def test_review_is_bound_to_evidence_and_valid_refs(self):
        selected = [dict(message(1, "约稿"), match=True)]
        review = {"evidence_digest": evidence_digest(selected), "decisions": [
            {"evidence_ids": ["M1"], "status": "confirmed", "description": "人工确认选题"}]}
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/"review.json"
            path.write_text(json.dumps(review))
            self.assertEqual(len(read_review(path, selected)), 1)
            with self.assertRaises(ValueError):
                read_review(path, [dict(selected[0], body="changed")])
            review["decisions"][0]["evidence_ids"] = ["missing"]
            path.write_text(json.dumps(review))
            with self.assertRaises(ValueError):
                read_review(path, selected)

    def test_output_rejects_git_source_and_existing_directory(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root/"repository").mkdir()
            (root/"repository"/".git").write_text("gitdir: example")
            for dest, source in ((root, []), (root/"repository"/"run", []),
                                 (root/"original"/"run", [root/"original"])):
                with self.assertRaises(ValueError):
                    output_path(dest, source)

    def test_cli_bundle_manifest_permissions_and_input_unchanged(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root/"chat.json"
            original = json.dumps({"snapshot": "synthetic-snapshot", "items": [
                {"chat_id": "demo-editorial", "content": "约稿：修改配图", "time": "2026-01-01"},
                {"chat_id": "demo-other", "type": 49, "content": "flattened"}]}).encode()
            source.write_bytes(original)
            asset = root/"example.txt"
            asset.write_bytes(b"synthetic asset")
            dest = root/"run"
            with contextlib.redirect_stdout(io.StringIO()):
                main([str(source), "--output", str(dest), "--asset", str(asset)])
            bundle = json.loads((dest/"evidence.json").read_text())
            self.assertEqual(source.read_bytes(), original)
            self.assertEqual(bundle["sources"][0]["sha256"], hashlib.sha256(original).hexdigest())
            self.assertEqual(bundle["assets"][0]["status"], "provided_unverified")
            self.assertEqual(len(bundle["coverage_gaps"]), 1)
            manifest = json.loads((dest/"manifest.json").read_text())
            for item in manifest["outputs"]:
                path = dest/item["file"]
                self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), item["sha256"])
                if os.name == "posix":
                    self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            if os.name == "posix":
                self.assertEqual(dest.stat().st_mode & 0o777, 0o700)
            with contextlib.redirect_stdout(io.StringIO()):
                main([str(source), "--output", str(root/"reviewed"), "--asset", str(asset),
                      "--review", str(dest/"review-template.json")])
            with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
                main([str(source), "--output", str(dest)])


if __name__ == "__main__":
    unittest.main()
