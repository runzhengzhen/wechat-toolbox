import importlib.util
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location("public_boundary", Path(__file__).resolve().parents[1] / "tools/check_public_tree.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class PublicBoundaryTests(unittest.TestCase):
    def test_private_payloads_are_blocked_without_echoing_values(self):
        private_id = b"wxid_" + b"not_a_demo_account"
        failures = module.scan_payload("sample.txt", private_id)
        self.assertTrue(failures)
        self.assertNotIn(private_id.decode(), "\n".join(failures))
        self.assertTrue(module.scan_payload("sample.txt", b"/Users/" + b"someone/private"))
        self.assertTrue(module.scan_payload("sample.txt", b'"aeskey": "' + b"a" * 32 + b'"'))

    def test_synthetic_demo_is_permitted(self):
        self.assertEqual(module.scan_payload("demo.py", b'account = "wxid_demo"'), [])


if __name__ == "__main__":
    unittest.main()
