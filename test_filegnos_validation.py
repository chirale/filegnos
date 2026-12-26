"""Ensure capability gaps cannot produce a successful strict validation report."""

import io
import unittest
from unittest.mock import patch

from tools.check_filegnos import CapabilityResult, build_report


class ValidationTests(unittest.TestCase):
    def report_for(self, case, *, required=True):
        suite = unittest.defaultTestLoader.loadTestsFromTestCase(case)
        test_ids = [test.id() for test in suite]
        result = unittest.TextTestRunner(stream=io.StringIO(), resultclass=CapabilityResult).run(suite)
        with patch("tools.check_filegnos.CAPABILITY_TESTS", {"fixture": test_ids}):
            return build_report(result, ["fixture"] if required else [])

    def test_passing_capability_is_verified(self):
        class Fixture(unittest.TestCase):
            def test_pass(self):
                self.assertEqual(1 + 1, 2)

        report = self.report_for(Fixture)
        self.assertTrue(report["summary"]["successful"])
        self.assertTrue(report["capabilities"]["fixture"]["verified"])

    def test_skipped_capability_fails_only_when_required(self):
        class Fixture(unittest.TestCase):
            def test_unavailable(self):
                self.skipTest("fixture cannot bind sockets")

        report = self.report_for(Fixture)
        self.assertFalse(report["summary"]["successful"])
        self.assertEqual(report["unmet_capabilities"], ["fixture"])
        evidence = report["capabilities"]["fixture"]["tests"][0]
        self.assertEqual(evidence["status"], "skipped")
        self.assertEqual(evidence["detail"], "fixture cannot bind sockets")
        self.assertTrue(self.report_for(Fixture, required=False)["summary"]["successful"])

    def test_missing_test_does_not_count_as_verified(self):
        class Fixture(unittest.TestCase):
            def test_pass(self):
                pass

        result = unittest.TextTestRunner(stream=io.StringIO(), resultclass=CapabilityResult).run(
            unittest.defaultTestLoader.loadTestsFromTestCase(Fixture))
        with patch("tools.check_filegnos.CAPABILITY_TESTS", {"fixture": ["removed.test"]}):
            report = build_report(result, ["fixture"])
        self.assertFalse(report["summary"]["successful"])
        self.assertEqual(report["capabilities"]["fixture"]["tests"][0]["status"], "not_run")

    def test_failing_subtest_invalidates_containing_test(self):
        class Fixture(unittest.TestCase):
            def test_subtests(self):
                with self.subTest(transport="stream"):
                    self.fail("wire failure")

        report = self.report_for(Fixture)
        self.assertFalse(report["summary"]["successful"])
        self.assertEqual(report["capabilities"]["fixture"]["tests"][0]["status"], "failed")

    def test_cleanup_error_prevents_verification(self):
        class Fixture(unittest.TestCase):
            def test_cleanup(self):
                def broken_cleanup():
                    raise OSError("socket cleanup failed")
                self.addCleanup(broken_cleanup)

        report = self.report_for(Fixture)
        self.assertFalse(report["summary"]["successful"])
        self.assertEqual(report["capabilities"]["fixture"]["tests"][0]["status"], "error")

    def test_empty_suite_is_not_successful(self):
        result = unittest.TextTestRunner(stream=io.StringIO(), resultclass=CapabilityResult).run(
            unittest.TestSuite())
        self.assertFalse(build_report(result)["summary"]["successful"])


if __name__ == "__main__":
    unittest.main()
