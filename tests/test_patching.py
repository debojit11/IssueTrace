from issue_agent.nodes.patching import (
    find_snippet_occurrences,
    format_occurrence_contexts,
    validate_patch_structure,
)
from issue_agent.patch_utils import build_unified_diff


def test_duplicate_snippet_positions_are_reported_in_order():
    source = "before\nvalue = old\nmiddle\nvalue = old\nafter\n"

    positions = find_snippet_occurrences(source, "value = old")

    assert positions == [7, 26]
    assert "Occurrence 0:" in format_occurrence_contexts(
        source,
        "value = old",
        positions,
    )
    assert "Occurrence 1:" in format_occurrence_contexts(
        source,
        "value = old",
        positions,
    )


def test_slice_replacement_changes_only_selected_occurrence():
    source = "value = old\nvalue = old\n"
    snippet = "value = old"
    positions = find_snippet_occurrences(source, snippet)
    selected_position = positions[1]

    updated = (
        source[:selected_position]
        + "value = new"
        + source[selected_position + len(snippet):]
    )

    assert updated == "value = old\nvalue = new\n"


def test_generated_single_file_diff_is_structurally_valid():
    patch = build_unified_diff(
        "value = old\n",
        "value = new\n",
        "src/example.py",
    )

    assert validate_patch_structure(
        patch,
        "src/example.py",
    ) == []
