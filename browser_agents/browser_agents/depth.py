"""How far a launched run goes on a task (tasks.depth, schedules.depth).

rapide: does what is asked and stops (first page of results, nothing re-measured) — the run ends in minutes;
normal: the default, reads what matters and checks before `termine`;
fond:   the whole job — every result page, each item's detail, measured values (launcher.DEPTH), up to CLAUDE_MAX_MINUTES.
The level shapes the prompt of the run (launcher.rules_for) and its time ceiling (launcher.max_minutes); nothing else
in the pipeline changes with it."""

CHOICES = ("rapide", "normal", "fond")
DEFAULT = "normal"
LABELS = {"rapide": "Quick", "normal": "Normal", "fond": "Thorough"}
# minutes a run may last at each level (« à fond » is also capped by CLAUDE_MAX_MINUTES, the machine-wide ceiling)
MINUTES = {"rapide": 10, "normal": 20, "fond": 60}
# minutes one `admin run` (the autopilot) may last inside a launched run: it must leave the agent time to report
RUN_MINUTES = {"rapide": 5, "normal": 12, "fond": 20}


class BadDepth(ValueError):
    pass


def check(value) -> str:
    """The level, or the default when empty; BadDepth (a ValueError) for anything else."""
    v = (value or "").strip().lower()
    # typed words: the English labels of the page, and the French ones (CLI flags, old messages and habits) still work
    v = {"à fond": "fond", "a fond": "fond", "profond": "fond", "complet": "fond",
         "quick": "rapide", "fast": "rapide", "thorough": "fond", "deep": "fond", "full": "fond", "complete": "fond"}.get(v, v)
    if not v:
        return DEFAULT
    if v not in CHOICES:
        raise BadDepth(f"unknown level: {value!r} (quick, normal or thorough)")
    return v
