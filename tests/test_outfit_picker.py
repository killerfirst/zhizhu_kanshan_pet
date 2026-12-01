"""A user can choose an available local outfit from the pet menu."""

from kanshan_pet.ui.outfit_catalog_loader import OutfitChoice
from kanshan_pet.ui.outfit_picker import OutfitPicker
from PySide6.QtTest import QSignalSpy
from tests.test_outfit_switching import make_pet


def test_picker_marks_current_and_disables_invalid_outfit(qt_app):
    picker = OutfitPicker()
    try:
        picker.set_outfits(
            (
                OutfitChoice("classic", "经典看山", True),
                OutfitChoice("winter", "冬装", True),
                OutfitChoice("broken", "损坏", False, "缺少动画"),
            ),
            "classic",
        )
        assert picker.buttons["classic"].isEnabled() is False
        assert "当前" in picker.buttons["classic"].text()
        assert picker.buttons["winter"].isEnabled()
        assert not picker.buttons["broken"].isEnabled()
        assert picker.buttons["broken"].text() == "损坏（不可用）"
        assert picker.buttons["broken"].toolTip() == "缺少动画"
        spy = QSignalSpy(picker.outfit_selected)
        picker.buttons["winter"].click()
        assert spy.count() == 1
        assert spy.at(0)[0] == "winter"
    finally:
        picker.close()


def test_long_manifest_error_does_not_expand_picker(qt_app):
    picker = OutfitPicker()
    try:
        reason = "invalid character manifest: E:\\very\\long\\private\\path\\" + "x" * 300
        picker.set_outfits(
            (
                OutfitChoice("classic", "经典看山", True),
                OutfitChoice("broken", "损坏装扮", False, reason),
            ),
            "classic",
        )
        assert picker.width() <= 360
        assert picker.buttons["broken"].text() == "损坏装扮（不可用）"
        assert picker.buttons["broken"].toolTip() == reason
    finally:
        picker.close()


def test_pet_menu_opens_picker_and_switches_without_losing_other_actions(
    qt_app, tmp_path, monkeypatch
):
    pet, _root = make_pet(qt_app, tmp_path, monkeypatch)
    try:
        assert pet._menu._buttons_by_label["桌宠装扮"].isEnabled()
        assert pet._menu._buttons_by_label["退出"].isEnabled()
        pet._menu._buttons_by_label["桌宠装扮"].click()
        qt_app.processEvents()
        assert pet._outfit_picker.isVisible()
        pet._outfit_picker.buttons["winter"].click()
        qt_app.processEvents()
        assert pet.active_outfit_id == "winter"
    finally:
        pet.close()
