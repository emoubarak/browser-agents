"""A task's copy is made while the profile's own browser runs: Chrome deletes files between the listing of a folder and
their copy (task 2148, 14/12/2026: `.com.google.Chrome.VariationsSeedV2.APc9R4`, the whole copy refused)."""
import shutil

import pytest

from browser_agents import service


@pytest.fixture
def profile(tmp_path, monkeypatch):
    src = tmp_path / "pro"
    (src / "Default" / "Sessions").mkdir(parents=True)
    (src / "Default" / "Cookies").write_text("cookies")
    (src / "Default" / "Sessions" / "Tabs_1").write_text("tabs")
    (src / "Local State").write_text("{}")
    monkeypatch.setattr(service.time, "sleep", lambda s: None)
    return src


def _vanishing(monkeypatch, victim, times):
    """`victim` is listed, then removed before its copy, on the first `times` copies."""
    real, copies = service._COPY_SKIP, []

    def skip(folder, names):
        out = real(folder, names)
        if str(folder) == str(victim.parent):
            copies.append(1)
            if len(copies) <= times:
                shutil.rmtree(victim) if victim.is_dir() else victim.unlink()
                monkeypatch.setattr(service.time, "sleep", lambda s: victim.write_text("back"))
        return out
    monkeypatch.setattr(service, "_COPY_SKIP", skip)
    return copies


def test_chromes_temporary_files_are_not_copied(profile, tmp_path):
    (profile / ".com.google.Chrome.VariationsSeedV2.APc9R4").write_text("half")
    service._copy_profile(profile, tmp_path / "copy")
    assert sorted(p.name for p in (tmp_path / "copy").iterdir()) == ["Default", "Local State"]


def test_a_file_gone_during_the_copy_makes_it_start_again(profile, tmp_path, monkeypatch):
    victim = profile / "Default" / "Cookies-journal"
    victim.write_text("journal")
    copies = _vanishing(monkeypatch, victim, times=1)
    service._copy_profile(profile, tmp_path / "copy")
    assert len(copies) == 2
    assert (tmp_path / "copy" / "Default" / "Cookies-journal").read_text() == "back"


def test_a_file_gone_every_time_does_not_refuse_the_copy(profile, tmp_path, monkeypatch):
    victim = profile / "Default" / "Cookies-journal"
    victim.write_text("journal")
    copies = _vanishing(monkeypatch, victim, times=99)
    service._copy_profile(profile, tmp_path / "copy")
    assert len(copies) == 3
    assert (tmp_path / "copy" / "Default" / "Cookies").read_text() == "cookies"
    assert (tmp_path / "copy" / "Default" / "Sessions" / "Tabs_1").read_text() == "tabs"


def test_a_folder_gone_during_the_copy(profile, tmp_path, monkeypatch):
    copies = _vanishing(monkeypatch, profile / "Default" / "Sessions", times=1)
    monkeypatch.setattr(service.time, "sleep", lambda s: None)
    service._copy_profile(profile, tmp_path / "copy", tries=1)
    assert len(copies) == 1 and (tmp_path / "copy" / "Default" / "Cookies").read_text() == "cookies"


def test_any_other_error_is_raised(profile, tmp_path, monkeypatch):
    def full(*a, **k):   # not a chmod: the clean-container run is root, which reads everything
        raise shutil.Error([(str(profile / "Default" / "Cookies"), "copy", "[Errno 28] No space left on device")])
    monkeypatch.setattr(service.shutil, "copytree", full)
    with pytest.raises(shutil.Error, match="Errno 28"):
        service._copy_profile(profile, tmp_path / "copy")


def test_a_copy_removed_under_us_is_raised(profile, tmp_path, monkeypatch):
    dst = tmp_path / "copy" / "Local State"

    def removed(*a, **k):
        raise shutil.Error([(str(profile / "Local State"), str(dst), f"[Errno 2] No such file or directory: {str(dst)!r}")])
    monkeypatch.setattr(service.shutil, "copytree", removed)
    with pytest.raises(shutil.Error):
        service._copy_profile(profile, tmp_path / "copy")
