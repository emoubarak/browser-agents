"""The worker entrypoint's Chrome flags (#107): a lateral touch swipe must not send the tab back in history."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def disable_features_flags() -> list[str]:
    """Every --disable-features flag the entrypoint can pass to Chrome, one per mode (proxy / direct)."""
    entry = (ROOT / "worker" / "entrypoint.sh").read_text()
    return re.findall(r"--disable-features=([A-Za-z][A-Za-z0-9,]*)", entry)


def test_a_lateral_touch_swipe_cannot_send_the_tab_back_in_history():
    # Chrome's "back" gesture on a lateral swipe would lose the take-over login page (#107): the feature must be
    # disabled in both modes. Chrome keeps only the last --disable-features, so each mode carries ONE flag with it.
    flags = disable_features_flags()
    assert len(flags) == 2   # one flag per mode: proxy and direct
    assert all("OverscrollHistoryNavigation" in f.split(",") for f in flags)


def test_the_proxy_mode_keeps_its_own_disabled_features_in_the_same_single_flag():
    # merging must not drop what proxy mode already disabled (the provider bills every byte: no background downloads)
    flags = disable_features_flags()
    proxy = [f for f in flags if "OptimizationGuideModelDownloading" in f]
    assert len(proxy) == 1
    for feature in ("OptimizationHintsFetching", "OptimizationTargetPrediction", "OptimizationHints", "OverscrollHistoryNavigation"):
        assert feature in proxy[0].split(",")
