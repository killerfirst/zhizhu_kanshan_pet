import json

import pytest
import server.kanshan_api.provider.secret_store as secret_module
from server.kanshan_api.provider.secret_store import SecretConfigurationError, SecretStore


@pytest.mark.parametrize("layout", ["source", "flat", "both", "missing"])
def test_secret_store_resolves_deployment_layouts(monkeypatch, tmp_path, layout):
    package = tmp_path / "kanshan_api"
    monkeypatch.setattr(secret_module, "__file__", str(package / "provider/secret_store.py"))
    for label, directory in (("source", tmp_path), ("flat", package)):
        if layout in (label, "both"):
            private = directory / ".secrets"
            private.mkdir(parents=True)
            (private / "zhihu-agent-secrets.json").write_text(
                json.dumps({"secrets": [f"synthetic-{label}"]}), encoding="utf-8"
            )
    expected = {
        "source": ("synthetic-source",),
        "flat": ("synthetic-flat",),
        "both": ("synthetic-flat",),
        "missing": (),
    }
    assert SecretStore().load() == expected[layout]


def test_secret_store_loads_up_to_five_secrets_in_file_order(tmp_path):
    path = tmp_path / "secrets.json"
    secrets = [f"synthetic-secret-{index}" for index in range(1, 6)]
    path.write_text(json.dumps({"secrets": secrets}), encoding="utf-8")

    assert SecretStore(path).load() == tuple(secrets)


def test_secret_store_returns_empty_when_file_is_missing(tmp_path):
    assert SecretStore(tmp_path / "missing.json").load() == ()


def test_secret_store_returns_empty_for_empty_list(tmp_path):
    path = tmp_path / "secrets.json"
    path.write_text('{"secrets": []}', encoding="utf-8")

    assert SecretStore(path).load() == ()


def test_secret_store_sanitizes_non_utf8_config(tmp_path):
    path = tmp_path / "secrets.json"
    path.write_bytes(b"\xff")

    with pytest.raises(SecretConfigurationError) as raised:
        SecretStore(path).load()

    assert "\xff" not in str(raised.value)


def test_secret_store_does_not_keep_config_contents_in_exception_chain(tmp_path):
    path = tmp_path / "secrets.json"
    path.write_text('{"secrets":["synthetic-secret"]', encoding="utf-8")

    with pytest.raises(SecretConfigurationError) as raised:
        SecretStore(path).load()

    assert raised.value.__cause__ is None


@pytest.mark.parametrize(
    "contents",
    [
        "not-json",
        "[]",
        '{"other": ["synthetic-secret"]}',
        '{"secrets": ["synthetic-secret", 1]}',
        '{"secrets": ["synthetic-secret", "   "]}',
        '{"secrets": ["same-secret", "same-secret"]}',
        json.dumps({"secrets": [f"synthetic-secret-{index}" for index in range(6)]}),
    ],
)
def test_secret_store_rejects_invalid_config_without_echoing_values(tmp_path, contents):
    path = tmp_path / "secrets.json"
    path.write_text(contents, encoding="utf-8")

    with pytest.raises(SecretConfigurationError) as raised:
        SecretStore(path).load()

    assert "synthetic-secret" not in str(raised.value)
    assert "same-secret" not in str(raised.value)
