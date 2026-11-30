"""The competency weight moves from a setting into the compatibility rule version (D-076).

Versions that can still be edited (draft) get the parameter w_competency, with the
value the setting had (10 if it was never changed). Versions in force, approved or retired are
never edited; they fall back to the decided 10 until a new version is made. The setting row is
removed."""

from django.db import migrations

KEY = "matching.competency_weight"


def forwards(apps, schema_editor):
    RuleVersion = apps.get_model("intelligence", "RuleVersion")
    RuleSetting = apps.get_model("intelligence", "RuleSetting")
    row = RuleSetting.objects.filter(key=KEY).first()
    value = int(row.value) if row else 10
    for v in RuleVersion.objects.filter(rule_set__code="compatibility-default", status="draft"):
        params = v.definition.setdefault("parameters", {})
        if "w_competency" not in params:
            params["w_competency"] = {
                "label": "Trainer competency assessment: extra ranking points",
                "value": value,
                "approved": True,
                "decision": "D-076",
                "unit": "points of 100",
                "note": "A youth with a submitted assessment gets up to this many extra "
                "points in the ranking (their average out of 5, scaled). No assessment adds "
                "nothing and takes nothing away. It never changes the eligibility group. "
                "0 = shown beside the match only.",
            }
            v.save(update_fields=["definition"])
    RuleSetting.objects.filter(key=KEY).delete()


class Migration(migrations.Migration):
    dependencies = [("intelligence", "0008_availability_placement_source")]
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
