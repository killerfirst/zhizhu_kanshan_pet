"""Known logical states resolve only within the supplied outfit catalog."""

import pytest
from kanshan_pet.domain.outfit import resolve_animation
from kanshan_pet.ui.animation_catalog import load_catalog
from tests.test_outfit_catalog import make_outfit


def test_resolution_never_uses_another_pack(tmp_path):
    classic = load_catalog()
    winter = load_catalog(make_outfit(tmp_path))
    for state in (
        "reading",
        "thinking",
        "answering",
        "error",
        "feeding_wait",
        "feeding_thinking",
        "chewing",
        "feeding_celebrate",
    ):
        assert resolve_animation(winter, state).path == winter.animations["idle"].path
        assert resolve_animation(winter, state).path != classic.animations["idle"].path


def test_all_eleven_known_states_and_unknown_state(tmp_path):
    full = load_catalog(make_outfit(tmp_path, full=True))
    assert (
        len(
            {
                "idle",
                "clicked",
                "dragging",
                "reading",
                "thinking",
                "answering",
                "error",
                "feeding_wait",
                "feeding_thinking",
                "chewing",
                "feeding_celebrate",
            }
        )
        == 11
    )
    for state in full.animations:
        assert resolve_animation(full, state) == full.animations[state]
    with pytest.raises(ValueError, match="state"):
        resolve_animation(full, "unexpected")


def test_feeding_thinking_falls_back_to_same_outfits_thinking(tmp_path):
    import json

    manifest = make_outfit(tmp_path, full=True)
    raw = json.loads(manifest.read_text(encoding="utf-8"))
    raw["animations"].pop("feeding_thinking")
    manifest.write_text(json.dumps(raw), encoding="utf-8")
    catalog = load_catalog(manifest)
    assert resolve_animation(catalog, "feeding_thinking") == catalog.animations["thinking"]
