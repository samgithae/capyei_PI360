from django.db import migrations


def add(apps, schema_editor):
    """D-075: the Placement officer may view and record competency assessments. Project officers
    do not. Existing roles only gain permissions."""
    Role = apps.get_model("identity", "Role")
    for role in Role.objects.filter(is_system=True, name="Placement officer"):
        role.permissions = list(dict.fromkeys([*role.permissions, "ydm.view", "ydm.assess"]))
        role.save(update_fields=["permissions"])


class Migration(migrations.Migration):
    dependencies = [("identity", "0012_employer_review_permissions")]
    operations = [migrations.RunPython(add, migrations.RunPython.noop)]
