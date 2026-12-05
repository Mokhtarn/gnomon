"""Tests that need Windows (they import the app's wiring or FL's panel code, which load Win32
APIs) are skipped elsewhere, so the rest of the suite runs on any OS: 186 of 207 tests, checked
by running with the Windows-only modules blocked (EVALUATION.md, criterion 13)."""
import os
import sys

import pytest

WINDOWS_ONLY_FILES = ["test_fl_panels.py"]
WINDOWS_ONLY = {
    "test_ask.py::test_a_popup_question_is_answered_without_touching_the_engine",
    "test_ask.py::test_closing_the_popup_meanwhile_drops_the_answer",
    "test_ask.py::test_the_app_captures_the_screen_only_when_screen_was_on",
    "test_knowledge.py::test_a_popup_question_gets_the_matches_for_the_question_and_its_task",
    "test_ui_controls.py::test_hotkey_specs_include_esc_and_the_stop_key",
    "test_ui_controls.py::test_ctrl_alt_g_opens_the_bar_and_closes_it_when_open",
    "test_ui_controls.py::test_esc_closes_the_bar_and_stop_stops_the_task_and_closes_the_bar",
    "test_ui_controls.py::test_a_click_outside_the_open_bar_closes_it_and_reaches_the_app",
    "test_ui_controls.py::test_typing_and_clicks_inside_the_open_bar_are_not_the_apps",
    "test_ui_controls.py::test_typing_and_clicks_in_the_question_popup_are_not_the_apps",
    "test_watchdog.py::test_a_stalled_adapter_is_swapped_for_a_fresh_one_with_the_plans_reads_and_a_snapshot",
    "test_watchdog.py::test_if_the_fresh_one_cant_start_the_old_one_stays_for_the_next_try",
}
ON_WINDOWS = sys.platform == "win32" and not os.environ.get("GNOMON_TEST_AS_NON_WINDOWS")
collect_ignore = [] if ON_WINDOWS else WINDOWS_ONLY_FILES


def pytest_collection_modifyitems(config, items):
    if ON_WINDOWS:
        return
    skip = pytest.mark.skip(reason="needs Windows (Win32 APIs)")
    for item in items:
        if item.nodeid.split("tests/")[-1] in WINDOWS_ONLY:
            item.add_marker(skip)
