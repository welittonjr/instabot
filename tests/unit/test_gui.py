import pytest

gui = pytest.importorskip("instabot.handlers.gui")


@pytest.mark.parametrize(
    ("value", "text"),
    [(None, "-"), (0, "0"), (383855, "383.855"), (49.71, "49,7"), ("uma\n\nlegenda ", "uma legenda"), ("", "")],
)
def test_formato_dos_valores(value, text):
    assert gui.format_value(value) == text
