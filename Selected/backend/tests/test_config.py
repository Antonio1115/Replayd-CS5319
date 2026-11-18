import os

from app.config import load_env_file


def test_env_file_is_loaded_without_overriding_the_terminal(tmp_path, monkeypatch):
    env = tmp_path / ".env"
    env.write_text(
        '# comment\n\nREPLAYD_TEST_A=plain\nREPLAYD_TEST_B="quoted value"\nexport REPLAYD_TEST_C=\'single\'\n'
        "REPLAYD_TEST_D=from-file\nnot a setting\n",
        encoding="utf-8",
    )
    for key in ("REPLAYD_TEST_A", "REPLAYD_TEST_B", "REPLAYD_TEST_C"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("REPLAYD_TEST_D", "from-terminal")

    load_env_file(env)
    assert os.environ["REPLAYD_TEST_A"] == "plain"
    assert os.environ["REPLAYD_TEST_B"] == "quoted value"
    assert os.environ["REPLAYD_TEST_C"] == "single"
    assert os.environ["REPLAYD_TEST_D"] == "from-terminal"  # the terminal wins
    for key in ("REPLAYD_TEST_A", "REPLAYD_TEST_B", "REPLAYD_TEST_C"):
        monkeypatch.delenv(key)


def test_missing_env_file_is_fine(tmp_path):
    load_env_file(tmp_path / "nope.env")
