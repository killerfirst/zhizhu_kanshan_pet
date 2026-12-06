"""Desktop theme helpers, including bundled font registration."""

from kanshan_pet.ui.desktop_theme import install_application_font


def test_install_application_font_falls_back_without_bundled_font(qt_app, tmp_path):
    # An empty font directory must not raise and must leave the platform default.
    assert install_application_font(qt_app, font_dir=tmp_path) is None
