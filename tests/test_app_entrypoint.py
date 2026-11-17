from kanshan_pet.app import main


def test_client_entrypoint_is_importable() -> None:
    assert callable(main)
