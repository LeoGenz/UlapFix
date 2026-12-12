import subprocess

import pytest
import requests
from PIL import Image


@pytest.fixture(autouse=True)
def offline(monkeypatch, tmp_path):
    def blocked(*args, **kwargs):
        raise AssertionError("tests must not use the network or run programs")

    monkeypatch.setattr(requests, "get", blocked)
    monkeypatch.setattr(requests, "post", blocked)
    monkeypatch.setattr(subprocess, "run", blocked)
    monkeypatch.setattr("shutil.which", lambda name: None)
    monkeypatch.setattr("webbrowser.open", blocked)
    monkeypatch.setenv("ULAPFIX_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.chdir(tmp_path)


@pytest.fixture
def photo(tmp_path):
    path = tmp_path / "clue.jpg"
    exif = Image.Exif()
    exif[0x010F] = "TestCam"
    exif[0x8825] = {1: "N", 2: (35.0, 39.0, 30.96), 3: "E", 4: (139.0, 44.0, 43.44)}
    Image.new("RGB", (32, 32), "white").save(path, exif=exif)
    with path.open("ab") as handle:
        handle.write(b"\x00RAIJIN{hidden_in_tail}\x00")
    return path
