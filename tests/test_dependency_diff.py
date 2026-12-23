import copy
import unittest

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "veridex"))
from dependency_diff import changed_links


class ChangedLinksTest(unittest.TestCase):
    def test_changed_ids_sorted_and_empty_maps_equal_absent(self):
        before = {
            "Z": {"lib": "1.0"},
            "A": {"lib": "1.0"},
            "Gone": {"tool": "1"},
            "EmptyBefore": {},
        }
        after = {
            "Z": {"lib": "2.0"},
            "A": {"lib": "1.0"},
            "Added": {"tool": "2"},
            "EmptyAfter": {},
        }
        self.assertEqual(changed_links(before, after), ["Added", "Gone", "Z"])

    def test_adding_or_removing_linked_asset_changes_issue(self):
        before = {"ISSUE-1": {"keep": "1", "remove": "1"}}
        after = {"ISSUE-1": {"keep": "1", "add": "1"}}
        self.assertEqual(changed_links(before, after), ["ISSUE-1"])

    def test_rejects_malformed_or_blank_ids_and_versions(self):
        bad_inputs = (
            [],
            {"": {}},
            {"   ": {}},
            {1: {}},
            {"ISSUE-1": []},
            {"ISSUE-1": {"": "1"}},
            {"ISSUE-1": {1: "1"}},
            {"ISSUE-1": {"lib": ""}},
            {"ISSUE-1": {"lib": " \n"}},
            {"ISSUE-1": {"lib": None}},
        )
        for bad in bad_inputs:
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    changed_links(bad, {})
                with self.assertRaises(ValueError):
                    changed_links({}, bad)

    def test_does_not_mutate_inputs(self):
        before = {"ISSUE-1": {"lib": "1.0"}, "ISSUE-2": {}}
        after = {"ISSUE-1": {"lib": "2.0"}, "ISSUE-3": {"new": "1"}}
        before_snapshot = copy.deepcopy(before)
        after_snapshot = copy.deepcopy(after)
        self.assertEqual(changed_links(before, after), ["ISSUE-1", "ISSUE-3"])
        self.assertEqual(before, before_snapshot)
        self.assertEqual(after, after_snapshot)


if __name__ == "__main__":
    unittest.main()
