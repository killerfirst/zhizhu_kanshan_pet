import sys

import pytest
from kanshan_pet.infrastructure import runtime_paths


def test_source_worker_command(monkeypatch):
    monkeypatch.setattr(runtime_paths, "distribution_root", lambda: None)
    assert runtime_paths.worker_command() == (
        sys.executable,
        ["-m", "kanshan_pet.ocr.worker_main"],
    )


def test_compiled_root_is_executable_directory_not_working_directory(monkeypatch, tmp_path):
    monkeypatch.setattr(runtime_paths, "__compiled__", object(), raising=False)
    executable = tmp_path / "portable" / "KanshanPet.exe"
    monkeypatch.setattr(sys, "executable", str(executable))
    assert runtime_paths.distribution_root() == executable.parent.resolve()


def test_distribution_worker_uses_absolute_executable(monkeypatch, tmp_path):
    root = tmp_path / "看山 portable"
    monkeypatch.setattr(runtime_paths, "distribution_root", lambda: root)
    assert runtime_paths.worker_command() == (str(root / "worker" / "KanshanOCR.exe"), [])


def test_service_address_can_be_changed_after_build(monkeypatch, tmp_path):
    monkeypatch.setattr(runtime_paths, "distribution_root", lambda: tmp_path)
    monkeypatch.delenv("KNOWLEDGE_API_BASE_URL", raising=False)
    config = tmp_path / "knowledge_service.json"
    assert runtime_paths.knowledge_base_url() == "http://127.0.0.1:8000"
    config.write_text('{"base_url":"https://first.example/api/"}', encoding="utf-8")
    assert runtime_paths.knowledge_base_url() == "https://first.example/api"
    config.write_text('{"base_url":"https://second.example"}', encoding="utf-8")
    assert runtime_paths.knowledge_base_url() == "https://second.example"
    monkeypatch.setenv("KNOWLEDGE_API_BASE_URL", "http://localhost:8765")
    assert runtime_paths.knowledge_base_url() == "http://localhost:8765"
    assert (
        runtime_paths.knowledge_base_url("https://override.example") == "https://override.example"
    )


@pytest.mark.parametrize(
    "contents",
    [
        "not json",
        "{}",
        '{"base_url":"http://remote.example"}',
        '{"base_url":"https://user:password@remote.example"}',
    ],
)
def test_invalid_distribution_config_is_rejected(monkeypatch, tmp_path, contents):
    monkeypatch.setattr(runtime_paths, "distribution_root", lambda: tmp_path)
    monkeypatch.delenv("KNOWLEDGE_API_BASE_URL", raising=False)
    (tmp_path / "knowledge_service.json").write_text(contents, encoding="utf-8")
    with pytest.raises(ValueError):
        runtime_paths.knowledge_base_url()


def test_packaged_ocr_models_are_explicit_and_missing_model_fails(monkeypatch, tmp_path):
    monkeypatch.setattr(runtime_paths, "distribution_root", lambda: tmp_path)
    with pytest.raises(FileNotFoundError):
        runtime_paths.packaged_model_parameters()
    models = tmp_path / "rapidocr" / "models"
    models.mkdir(parents=True)
    for filename in runtime_paths.OCR_MODELS.values():
        (models / filename).write_bytes(b"synthetic")
    assert runtime_paths.packaged_model_parameters() == {
        key: str(models / filename) for key, filename in runtime_paths.OCR_MODELS.items()
    }
