"""The trainer competency instrument (D-074): six categories, 26 criteria, scored 1 to 5.

It follows the IYLDP template (planning/16): the six categories are the ones CAP-YEI named.
"Team work" appears under two categories and is two criteria. Scoring never counts a blank as zero:
a category is the mean of the criteria answered, and the total is the mean of the categories
that have at least one answer. The completed count is always shown with it (B15)."""

TEMPLATE = "iyldp-2"
SCALE = (1, 5)

CATEGORIES = [
    (
        "time",
        "Time management",
        [
            ("time.regular", "Regular attendance"),
            ("time.punctual", "Punctuality"),
            ("time.deadlines", "Meeting deadlines"),
        ],
    ),
    (
        "interpersonal",
        "Interpersonal skills",
        [
            ("interpersonal.teamwork", "Team work"),
            ("interpersonal.authority", "Dealing with authority"),
            ("interpersonal.external", "Dealing with people from the industry"),
            ("interpersonal.sensitivity", "Sensitivity"),
        ],
    ),
    (
        "communication",
        "Communication",
        [
            ("communication.participation", "Participation"),
            ("communication.listening", "Listening"),
            ("communication.talking", "Talking"),
            ("communication.content", "Content"),
            ("communication.comprehension", "Comprehension"),
            ("communication.body", "Body language"),
        ],
    ),
    (
        "maturity",
        "Maturity",
        [
            ("maturity.decisions", "Decision making"),
            ("maturity.focus", "Focus"),
            ("maturity.market", "Understanding of the job market"),
            ("maturity.responsibility", "Handling responsibility"),
            ("maturity.reporting", "Reporting"),
        ],
    ),
    (
        "leadership",
        "Leadership",
        [
            ("leadership.initiative", "Initiative"),
            ("leadership.teamwork", "Team work"),
            ("leadership.resourceful", "Resourcefulness"),
            ("leadership.creative", "Creativity"),
            ("leadership.stress", "Coping under stress"),
        ],
    ),
    (
        "personality",
        "Personality and attitude",
        [
            ("personality.etiquette", "Etiquette"),
            ("personality.confidence", "Confidence"),
            ("personality.grooming", "Grooming"),
        ],
    ),
]

CRITERIA = {code for _c, _l, items in CATEGORIES for code, _n in items}
TOTAL_CRITERIA = len(CRITERIA)


def describe() -> list:
    return [
        {"code": c, "label": label, "criteria": [{"code": k, "label": n} for k, n in items]}
        for c, label, items in CATEGORIES
    ]


def score(values: dict) -> dict:
    """Pure scoring of ``{criterion: 1..5}``. Blank is left out, never counted as zero."""
    cats, means = [], []
    for code, label, items in CATEGORIES:
        got = [values[k] for k, _n in items if values.get(k) is not None]
        mean = round(sum(got) / len(got), 2) if got else None
        if mean is not None:
            means.append(sum(got) / len(got))
        cats.append(
            {"code": code, "label": label, "mean": mean, "answered": len(got), "of": len(items)}
        )
    answered = sum(c["answered"] for c in cats)
    total = round(sum(means) / len(means), 2) if means else None
    return {"categories": cats, "total": total, "answered": answered, "of": TOTAL_CRITERIA}
