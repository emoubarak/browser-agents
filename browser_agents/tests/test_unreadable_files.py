"""#24: one attachment the back-office container cannot read took the whole task page down.
On 15/11 at 21:35 GET /api/tasks?limit=500 answered 500 on every refresh: 14 video.mp4 of tasks 347 to 369
were hard links (os.link) to renders made outside the data folder, so they kept the SELinux label of their
source (user_home_t) and the container was refused the read. The list now survives it: the file is skipped,
named on its task, and the journal says why, once."""
import os

from browser_agents import app, outputs, service


def _say_the_read_is_refused(monkeypatch, *paths):
    """SELinux does not exist in a test: hand the refusal to os.access for these paths only. Such a file shows
    its name and its size; the read itself is what the container is refused."""
    real = os.access
    wanted = {str(p) for p in paths}
    monkeypatch.setattr(os, "access", lambda p, mode: False if str(p) in wanted else real(p, mode))


def test_attached_keeps_the_readable_files_and_names_the_other(tmp_path, monkeypatch, capsys):
    d = outputs.files_dir(tmp_path, 7)
    d.mkdir(parents=True, exist_ok=True)
    (d / "proof.png").write_bytes(b"\x89PNG")
    (d / "clip.mp4").write_bytes(b"video")
    d.joinpath("gone.mp4").symlink_to(tmp_path / "outside" / "nothere.mp4")   # nothing behind the link
    (d / "sub").mkdir()                                                      # a folder is not an attachment
    _say_the_read_is_refused(monkeypatch, d / "clip.mp4")

    blocked = []
    assert outputs.attached(tmp_path, 7, blocked) == {"proof.png"}
    assert sorted(blocked) == ["clip.mp4", "gone.mp4"]
    err = capsys.readouterr().err
    assert err.count("clip.mp4") == 1 and err.count("gone.mp4") == 1 and "cannot read" in err
    outputs.attached(tmp_path, 7, blocked)          # the next refresh does not repeat the journal line
    assert capsys.readouterr().err == ""
    assert outputs.attached(tmp_path / "no-such-folder", 8) == set()


def test_the_task_list_survives_one_unreadable_attachment(tmpdb, tmp_path, monkeypatch, capsys):
    service.create_profile(tmpdb, "p")
    good = service.add_task(tmpdb, "p", "read the page", [])
    bad = service.add_task(tmpdb, "p", "publish the video", [])
    monkeypatch.setattr(app, "DATA", tmp_path)

    gd = outputs.files_dir(tmp_path, good)
    gd.mkdir(parents=True, exist_ok=True)
    (gd / "proof.png").write_bytes(b"\x89PNG")
    bd = outputs.files_dir(tmp_path, bad)
    bd.mkdir(parents=True, exist_ok=True)
    (bd / "clip.mp4").write_bytes(b"video")
    _say_the_read_is_refused(monkeypatch, bd / "clip.mp4")

    rows = app.tasks(limit=500)                       # it used to die on the PermissionError: an empty page
    assert {r["id"] for r in rows} == {good, bad}     # every other task is still there
    t = next(r for r in rows if r["id"] == bad)
    assert t["files"] == [] and t["files_unreadable"] == ["clip.mp4"]
    assert next(r for r in rows if r["id"] == good)["files"] == ["proof.png"]

    err = capsys.readouterr().err
    assert "clip.mp4" in err and "cannot read" in err
    app.tasks(limit=500)
    assert capsys.readouterr().err == ""
