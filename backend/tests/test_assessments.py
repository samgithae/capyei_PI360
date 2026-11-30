"""D-074 to D-076 / NEW-019 to NEW-024, NEW-030, NEW-031: trainer competency assessments.
Synthetic data only."""

# ruff: noqa: F811  (pytest fixtures imported from other test modules)

import pytest
from django.urls import reverse  # noqa: F401

from apps.audit.models import AuditEvent
from apps.intelligence import instrument
from apps.participants.models import Participant

from .test_casework import JSON
from .test_suggestions import activate_compatibility
from .test_suggestions import api as login
from .test_suggestions import world as sworld  # noqa: F401

ALL = [k for _c, _l, items in instrument.CATEGORIES for k, _n in items]


def base(pid):
    return f"/api/v1/participants/{pid}/assessments"


@pytest.fixture
def admin(db, make_user):
    return login(make_user("admin", "Administrator"))


@pytest.fixture
def kid(db):
    return Participant.objects.create(full_name_source="Test Youth")


def put(c, kid, scores, **kw):
    return c.put(base(kid.pk) + "/draft", {"scores": scores, **kw}, content_type=JSON)


def test_the_instrument_has_six_categories_and_26_criteria(admin, kid):
    body = admin.get(base(kid.pk)).json()
    assert len(body["instrument"]) == 6 and len(ALL) == 26 == len(set(ALL))
    assert body["scale"] == [1, 5] and body["draft"] is None and body["history"] == []


def test_scoring_leaves_blanks_out_and_never_counts_them_as_zero():
    r = instrument.score({"time.regular": 4, "time.punctual": 4, "maturity.focus": 2})
    by = {c["code"]: c for c in r["categories"]}
    assert by["time"]["mean"] == 4.0 and by["time"]["answered"] == 2 and by["time"]["of"] == 3
    assert by["maturity"]["mean"] == 2.0 and by["leadership"]["mean"] is None
    assert r["total"] == 3.0 and r["answered"] == 3 and r["of"] == 26
    assert instrument.score({})["total"] is None


def test_scores_must_be_1_to_5_and_known(admin, kid):
    assert put(admin, kid, {"time.regular": 6}).status_code == 409
    assert put(admin, kid, {"time.regular": 0}).status_code == 409
    assert put(admin, kid, {"nope": 3}).status_code == 409
    assert put(admin, kid, {"time.regular": 5, "time.punctual": None}).status_code == 200


def test_draft_is_saved_then_submitted_and_locked(admin, kid):
    assert admin.post(base(kid.pk) + "/submit").status_code == 409  # nothing to submit
    put(admin, kid, {"time.regular": 3})
    put(admin, kid, {"time.regular": 4, "time.punctual": 5}, comment="Good term")
    body = admin.get(base(kid.pk)).json()
    assert body["draft"]["result"]["answered"] == 2 and body["history"] == []
    r = admin.post(base(kid.pk) + "/submit")
    assert r.status_code == 200 and r.json()["round"] == 1 and r.json()["status"] == "submitted"
    body = admin.get(base(kid.pk)).json()
    assert body["draft"] is None and len(body["history"]) == 1
    assert AuditEvent.objects.filter(action="assessment.submitted").exists()


def test_a_correction_replaces_but_keeps_the_old_one(admin, kid):
    put(admin, kid, {"time.regular": 2})
    first = admin.post(base(kid.pk) + "/submit").json()
    url = f"/api/v1/assessments/{first['id']}/correct"
    no_reason = admin.post(url, {"scores": {"time.regular": 4}}, content_type=JSON)
    assert (
        no_reason.status_code == 409 and no_reason.json()["errors"][0]["code"] == "reason_required"
    )
    ok = admin.post(url, {"scores": {"time.regular": 4}, "reason": "Typo"}, content_type=JSON)
    assert ok.status_code == 200 and ok.json()["round"] == 1
    history = admin.get(base(kid.pk)).json()["history"]
    assert {h["status"] for h in history} == {"submitted", "superseded"}
    old = next(h for h in history if h["status"] == "superseded")
    assert old["scores"] == {"time.regular": 2}  # the earlier values survive
    # the replaced one cannot be corrected again
    assert (
        admin.post(
            url, {"scores": {"time.regular": 5}, "reason": "x"}, content_type=JSON
        ).status_code
        == 409
    )
    assert AuditEvent.objects.filter(action="assessment.corrected", reason="Typo").exists()


def test_a_second_assessment_is_round_two(admin, kid):
    put(admin, kid, {"time.regular": 2})
    admin.post(base(kid.pk) + "/submit")
    put(admin, kid, {"time.regular": 5})
    assert admin.post(base(kid.pk) + "/submit").json()["round"] == 2


def test_only_administrators_and_placement_officers_record_them(make_user, kid):
    po = login(make_user("po", "Placement officer"))
    proj = login(make_user("proj", "Project officer"))
    assert po.get(base(kid.pk)).status_code in (200, 404)  # allowed; scope may hide the youth
    assert proj.get(base(kid.pk)).status_code == 403
    assert proj.put(base(kid.pk) + "/draft", {"scores": {}}, content_type=JSON).status_code == 403


def test_competency_is_shown_beside_the_match_but_never_changes_it(sworld, make_user, admin):
    activate_compatibility()
    wrong = Participant.objects.get(full_name_source="D Wrong skill")
    put(admin, wrong, dict.fromkeys(ALL, 5))
    admin.post(base(wrong.pk) + "/submit")
    body = admin.get(sworld["url"]).json()
    by = {s["name"]: s for s in body["suggestions"]}
    assert by["D Wrong skill"]["competency"]["total"] == 5.0
    assert by["D Wrong skill"]["group"] == "not_eligible"  # scenario 3: a rating cannot rescue it
    assert by["A Strong"]["competency"] is None  # no assessment is not a gap
    assert by["A Strong"]["group"] == "eligible"


def test_drafts_and_superseded_assessments_do_not_reach_matching(admin, kid):
    from apps.intelligence import assessments

    put(admin, kid, {"time.regular": 5})
    assert assessments.latest([kid.pk]) == {}
    first = admin.post(base(kid.pk) + "/submit").json()
    admin.post(
        f"/api/v1/assessments/{first['id']}/correct",
        {"scores": {"time.regular": 3}, "reason": "Checked"},
        content_type=JSON,
    )
    assert assessments.latest([kid.pk])[str(kid.pk)]["total"] == 3.0


def test_competency_adds_version_set_points_to_the_ranking_only(admin, sworld):
    activate_compatibility()
    strong = Participant.objects.get(full_name_source="A Strong")
    put(admin, strong, dict.fromkeys(ALL, 5))
    admin.post(base(strong.pk) + "/submit")

    def row(name):
        return {s["name"]: s for s in admin.get(sworld["url"]).json()["suggestions"]}[name]

    assert row("A Strong")["competency_points"] == 10  # B18: 10% of the fit, set by default
    assert row("A Strong")["score"] == 100  # the fit score itself is never changed
    assert row("B Partial")["competency_points"] == 0  # no assessment adds and takes nothing


def test_a_weight_of_zero_shows_the_assessment_without_changing_the_ranking(admin, sworld):
    activate_compatibility(competency=0)  # set in the rule version
    strong = Participant.objects.get(full_name_source="A Strong")
    put(admin, strong, dict.fromkeys(ALL, 5))
    admin.post(base(strong.pk) + "/submit")
    got = {s["name"]: s for s in admin.get(sworld["url"]).json()["suggestions"]}
    assert got["A Strong"]["competency_points"] == 0
    assert got["A Strong"]["competency"] is not None  # still shown beside the match


def test_a_version_without_the_parameter_uses_the_decided_default():
    from types import SimpleNamespace

    from apps.intelligence import services

    old = SimpleNamespace(definition={"factors": [], "parameters": {}})
    assert services.competency_weight(old) == 10
    new = lambda v: SimpleNamespace(  # noqa: E731
        definition={"parameters": {"w_competency": {"value": v, "approved": True}}}
    )
    assert services.competency_weight(new(25)) == 25
    assert services.competency_weight(new(400)) == 100
    assert services.competency_weight(new(-3)) == 0
    assert services.competency_weight(new(None)) == 10
