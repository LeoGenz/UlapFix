import json

import pytest
from typer.testing import CliRunner

from ulapfix.cli import app

runner = CliRunner()


@pytest.mark.parametrize("args", [[], ["scan"], ["find"], ["sun"], ["pin"]])
def test_help(args):
    assert runner.invoke(app, [*args, "--help"]).exit_code == 0


@pytest.mark.parametrize("target", ["35.6586, 139.7454", "-33.8568, 151.2153"])
def test_auto_pin_json(target, tmp_path):
    done = runner.invoke(app, [target, "--json"])
    assert done.exit_code == 0, done.output
    assert json.loads(done.output)["markers"]
    assert (tmp_path / "map.html").exists()


def test_save_scan(photo, tmp_path):
    done = runner.invoke(app, [str(photo), "--save", "case1", "--no-banner"])
    assert done.exit_code == 0, done.output
    for name in ("results.json", "summary.md", "map.html"):
        assert (tmp_path / "cases" / "case1" / name).exists()


def test_pin_negative_and_options():
    done = runner.invoke(app, ["pin", "-33.85, 151.21", "--project", "100", "90", "--json"])
    assert done.exit_code == 0, done.output


def test_error_and_menu():
    assert runner.invoke(app, ["nonsense"]).exit_code == 1
    assert runner.invoke(app, [], input="q\n").exit_code == 0
