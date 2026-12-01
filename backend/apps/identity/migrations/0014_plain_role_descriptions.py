"""Replace shipped role descriptions that quoted internal decision numbers with plain wording.

Only a description still exactly as shipped is changed, so anything an administrator wrote stays."""

from django.db import migrations

OLD_TO_NEW = {
    "Project officer": (
        "A placement officer limited to the projects assigned to them (D-085). Sees youth "
        "enrolled in those projects, including youth shared with another project. No project "
        "assigned means no access. Identifiable export is a grant to a named person, not part "
        "of this role (C-2).",
        "A placement officer limited to the projects assigned to them. Sees youth enrolled in "
        "those projects, including youth shared with another project. No project assigned "
        "means no access. Identifiable export is a grant to a named person, not part of this "
        "role.",
    ),
    "Assessor": (
        "Records YDM assessments for assigned cohorts. Off until D-024 confirms it.",
        "Records YDM assessments for assigned cohorts. Switched off until CAP-YEI confirms it.",
    ),
}


def forward(apps, schema_editor):
    Role = apps.get_model("identity", "Role")
    for name, (old, new) in OLD_TO_NEW.items():
        Role.objects.filter(name=name, description=old).update(description=new)


def backward(apps, schema_editor):
    Role = apps.get_model("identity", "Role")
    for name, (old, new) in OLD_TO_NEW.items():
        Role.objects.filter(name=name, description=new).update(description=old)


class Migration(migrations.Migration):
    dependencies = [("identity", "0013_placement_officer_assessments")]
    operations = [migrations.RunPython(forward, backward)]
