"""Profile tags (identities.tags): the categories the back-office groups and filters the profiles by."""
import pytest

from browser_agents import service
from browser_agents.service import Refused


def test_tags_normalised_and_listed(tmpdb):
    service._insert(tmpdb, "a"); service._insert(tmpdb, "b")
    assert service.set_tags(tmpdb, "a", ["  content ", "Content", "agency  work"]) == ["Content", "Agency work"]
    # another profile's spelling wins: one category, not two
    assert service.set_tags(tmpdb, "b", ["CONTENT", "agency WORK"]) == ["Content", "Agency work"]
    by = {p["name"]: p["tags"] for p in service.list_profiles(tmpdb)}
    assert by == {"a": ["Content", "Agency work"], "b": ["Content", "Agency work"]}
    assert service.set_tags(tmpdb, "a", []) == []


def test_tags_refused(tmpdb):
    service._insert(tmpdb, "a")
    with pytest.raises(Refused):
        service.set_tags(tmpdb, "a", ["x" * 25])
    with pytest.raises(Refused):
        service.set_tags(tmpdb, "a", ["<b>"])
    with pytest.raises(Refused):
        service.set_tags(tmpdb, "a", list("abcdef"))
    with pytest.raises(Refused):
        service.set_tags(tmpdb, "nobody", ["Content"])
