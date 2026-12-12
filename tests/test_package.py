import reelstudio


def test_package_import() -> None:
    assert reelstudio.__version__ == "0.1.0"
