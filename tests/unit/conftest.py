import pytest

from instabot.storage.reels import ReelRow, save_reels, set_file


@pytest.fixture
def db(tmp_path):
    """Banco com a (ana), b (bia) e c (bia, não baixado)."""
    path = tmp_path / "t.db"
    save_reels(path, [
        ReelRow(code, user, "2026-01-01", 1, 1, None, None, 1, None, "2026-02-01")
        for code, user in (("a", "ana"), ("b", "bia"), ("c", "bia"))
    ])
    for code in "ab":
        (tmp_path / f"{code}.mp4").touch()
        set_file(path, code, tmp_path / f"{code}.mp4")
    return path
