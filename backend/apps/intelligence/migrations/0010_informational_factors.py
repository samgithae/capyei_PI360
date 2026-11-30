"""Show the distance and the competency weight as information-only rows among the factors of
the compatibility rule set. Only draft versions are changed; versions in force, approved or
retired are never edited."""

from django.db import migrations

ROWS = [
    {
        "code": "B-NEAR", "label": "Near the workplace (distance)", "type": "distance",
        "operator": "within_km", "field": "participant.location",
        "value": {"param": "theta_distance_km"}, "unknown_policy": "flag",
        "note": "Information only: the distance the Location check counts as near. It is not "
        "a check of its own.",
        "informational": True,
    },
    {
        "code": "B-COMP", "label": "Trainer competency assessment", "type": "competency",
        "operator": "gte", "field": "participant.competency_average",
        "value": {"param": "w_competency"}, "unknown_policy": "flag",
        "note": "Information only: not a check and never a filter. A submitted assessment adds "
        "up to w_competency points to the ranking, scaled by the average out of 5 (D-076).",
        "informational": True,
    },
]  # fmt: skip


def forwards(apps, schema_editor):
    RuleVersion = apps.get_model("intelligence", "RuleVersion")
    for v in RuleVersion.objects.filter(rule_set__code="compatibility-default", status="draft"):
        have = {f.get("code") for f in v.definition.get("factors", [])}
        add = [dict(r) for r in ROWS if r["code"] not in have]
        if add:
            v.definition.setdefault("factors", []).extend(add)
            v.save(update_fields=["definition"])


class Migration(migrations.Migration):
    dependencies = [("intelligence", "0009_competency_weight_in_version")]
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
