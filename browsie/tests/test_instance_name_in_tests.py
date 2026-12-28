"""The suite must pass in any clone folder (#112): conftest pins BROWSIE_INSTANCE."""
import pytest

LONG_INSTANCE = "20261122-092711-cfd0-browsie-instance"   # the folder name that broke the suite


def test_instance_is_pinned_for_the_suite():
    from browsie import runtime, telegram

    assert runtime.INSTANCE == "browsie"
    assert telegram.INSTANCE == "browsie"
    assert len(telegram._cb("pdx", "a" * 32).encode()) <= 64
    assert len(telegram._cb("pw", telegram._ref("a" * 32), 39, telegram._key("x")).encode()) <= 64


def test_callback_data_over_64_bytes_is_refused_whatever_the_instance_name(monkeypatch):
    """_cb's refusal does not change (#112): a long instance name makes the same parts refused, never truncated."""
    from browsie import telegram

    monkeypatch.setattr(telegram, "INSTANCE", LONG_INSTANCE)
    with pytest.raises(ValueError):
        telegram._cb("pdx", "a" * 32)
    with pytest.raises(ValueError):
        telegram._cb("tl", "@" + "x" * 60, 0)
