"""Run the suite and report capabilities exercised by actual filesystem tests."""

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import platform
import sqlite3
import sys
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

# Explicit test IDs make removed/renamed tests a coverage gap, not a silent pass.
CAPABILITY_TESTS = {
    "unix_stream": [
        "test_filegnos_ipc.IPCTests.test_roundtrip_and_pagination",
        "test_filegnos_ipc.IPCTests.test_real_index_search_get_and_relations",
        "test_filegnos_ipc.IPCTests.test_watch_and_enrichment_serve_last_committed_checkpoint",
        "test_filegnos_ipc.IPCTests.test_malformed_and_oversized_wire_input",
    ],
    "unix_datagram": [
        "test_filegnos_ipc.IPCTests.test_datagram_when_supported",
    ],
    "linux_uid_isolation": [
        "tools.linux_uids.LinuxUIDTests.test_stream",
        "tools.linux_uids.LinuxUIDTests.test_datagram",
    ],
    "posix_permissions": [
        "test_filegnos_state.StateTests.test_database_wal_and_shm_are_private_even_with_permissive_umask",
        "test_filegnos_core.CoreTests.test_real_unreadable_directory_preserves_checkpoint",
        "test_filegnos_ipc.IPCTests.test_shared_socket_parent_is_rejected",
        "test_filegnos_ipc.IPCTests.test_socket_permissions_are_private",
    ],
    "socket_recovery": [
        "test_filegnos_launcher.LauncherTests.test_serve_recovers_after_crash_and_excludes_a_second_server",
        "test_filegnos_launcher.LauncherTests.test_launcher_recovers_only_on_startup_and_keeps_checkpoint",
        "test_filegnos_launcher.LauncherTests.test_simultaneous_launchers_share_a_single_service",
        "test_filegnos_launcher.LauncherTests.test_unlocked_bound_or_unresponsive_listener_is_not_stale",
        "test_filegnos_launcher.LauncherTests.test_unsafe_endpoint_is_never_replaced",
        "test_filegnos_launcher.LauncherTests.test_unsafe_service_lock_prevents_recovery",
        "test_filegnos_launcher.LauncherTests.test_replacement_during_probe_and_uncertain_errors_are_preserved",
    ],
    "symlinks": [
        "test_filegnos_core.CoreTests.test_symlink_directory_is_visible_but_never_traversed",
        "test_filegnos_semantic.SemanticTests.test_symlink_is_not_followed",
    ],
    "hardlinks": [
        "test_filegnos_core.CoreTests.test_hardlinks_count_apparent_and_unique_bytes_separately",
    ],
    "filesystem_races": [
        "test_filegnos_semantic.SemanticTests.test_changes_during_read_discard_facts",
        "test_filegnos_semantic.SemanticTests.test_replacement_before_open_discards_facts",
        "test_filegnos_core.CoreTests.test_deleted_file_before_enrichment_is_stale",
    ],
}


class CapabilityResult(unittest.TextTestResult):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.passed = set()

    def addSuccess(self, test):
        super().addSuccess(test)
        self.passed.add(test.id())


def build_report(result, required=()):
    outcomes = {test_id: {"status": "passed"} for test_id in result.passed}
    for entries, status in ((result.skipped, "skipped"),
                            (result.expectedFailures, "expected_failure"),
                            (result.failures, "failed"), (result.errors, "error")):
        for test, detail in entries:
            # A failing subtest invalidates coverage for its containing test.
            test_id = getattr(test, "test_case", test).id()
            outcomes[test_id] = {"status": status, "detail": detail}
    for test in result.unexpectedSuccesses:
        outcomes[test.id()] = {"status": "unexpected_success"}
    capabilities = {}
    for name, test_ids in CAPABILITY_TESTS.items():
        evidence = [{"id": test_id, **outcomes.get(test_id, {"status": "not_run"})}
                    for test_id in test_ids]
        capabilities[name] = {"verified": all(t["status"] == "passed" for t in evidence),
                              "tests": evidence}
    unmet = sorted(name for name in required if not capabilities[name]["verified"])
    successful = result.wasSuccessful() and result.testsRun > 0 and not unmet
    return {
        "schema_version": 1,
        "environment": {"python": platform.python_version(), "platform": platform.platform(),
                        "machine": platform.machine(), "sqlite": sqlite3.sqlite_version,
                        "os_name": os.name},
        "summary": {"tests_run": result.testsRun, "passed": len(result.passed),
                    "failures": len(result.failures), "errors": len(result.errors),
                    "skipped": len(result.skipped),
                    "expected_failures": len(result.expectedFailures),
                    "unexpected_successes": len(result.unexpectedSuccesses),
                    "successful": successful},
        "required_capabilities": sorted(required), "unmet_capabilities": unmet,
        "capabilities": capabilities, "tests": dict(sorted(outcomes.items())),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path(".filegnos/test-report.json"))
    parser.add_argument("--require", choices=sorted(CAPABILITY_TESTS), action="append", default=[],
                        help="Require a capability (repeatable). linux_uid_isolation starts Docker containers")
    parser.add_argument("--require-platform-capabilities", action="store_true",
                        help="Require stream, hardlinks and races; on POSIX also socket recovery, datagrams, permissions and symlinks")
    args = parser.parse_args(argv)
    required = set(args.require)
    if args.require_platform_capabilities:
        required.update(("unix_stream", "hardlinks", "filesystem_races"))
        if os.name == "posix":
            required.update(("unix_datagram", "posix_permissions", "symlinks", "socket_recovery"))
    started = time.perf_counter()
    suite = unittest.defaultTestLoader.discover(str(ROOT), pattern="test_filegnos*.py")
    # Docker access is opt-in. The Linux workflow explicitly requires both transports.
    if "linux_uid_isolation" in required:
        suite.addTests(unittest.defaultTestLoader.loadTestsFromNames(CAPABILITY_TESTS["linux_uid_isolation"]))
    result = unittest.TextTestRunner(verbosity=2, resultclass=CapabilityResult).run(suite)
    report = build_report(result, required)
    report["completed_at"] = datetime.now(timezone.utc).isoformat()
    report["duration_seconds"] = round(time.perf_counter() - started, 6)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    for name, evidence in report["capabilities"].items():
        print(f"{name}: {'verified' if evidence['verified'] else 'not verified'}")
    if report["unmet_capabilities"]:
        print("Required capabilities not verified: " + ", ".join(report["unmet_capabilities"]),
              file=sys.stderr)
    print(f"Report: {args.output}")
    return 0 if report["summary"]["successful"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
