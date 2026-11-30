from django.db import migrations

FLAGS = {
    "participants.disability": (
        "Ask each youth whether they have a disability (Yes or No, with an optional description), "
        "on the youth record and in the youth portal. Every access is logged. Off by default. "
        "Provisional until D-089 and D-090 are decided."
    ),
    "portal.self_registration": (
        "Let a young person register themselves from the public sign-up page, without an "
        "invitation. Registrations wait in a queue for staff to link or create the youth record. "
        "Off by default."
    ),
}


def seed(apps, schema_editor):
    """Create both switches, off, so administrators can find and turn them on."""
    FeatureFlag = apps.get_model("configuration", "FeatureFlag")
    for key, description in FLAGS.items():
        FeatureFlag.objects.get_or_create(key=key, defaults={"description": description, "enabled": False})


class Migration(migrations.Migration):
    dependencies = [("configuration", "0014_course_relax_project")]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
