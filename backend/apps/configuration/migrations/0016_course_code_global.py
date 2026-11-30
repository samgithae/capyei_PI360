"""NEW-006 step 2: a course code names one course across all projects (D-071).

Refuses to run while two courses share a code, so nothing is merged or renamed behind anyone's
back. Resolve them first with ``course_code_report`` and ``course_merge``.
"""

from django.db import migrations, models
from django.db.models.functions import Lower


def refuse_clashes(apps, schema_editor):
    seen = {}
    for pk, code in apps.get_model("configuration", "Course").objects.values_list("pk", "code"):
        seen.setdefault(code.strip().upper(), []).append(pk)
    clashes = sorted(c for c, ids in seen.items() if len(ids) > 1)
    if clashes:
        raise RuntimeError(
            "Course codes used more than once: "
            + ", ".join(clashes)
            + ". Run course_code_report, then course_merge or rename, and migrate again."
        )


class Migration(migrations.Migration):

    dependencies = [
        ("configuration", "0015_disability_and_registration_flags"),
    ]

    operations = [
        migrations.RunPython(refuse_clashes, migrations.RunPython.noop),
        migrations.RemoveConstraint(model_name="course", name="uniq_course_code"),
        migrations.AddConstraint(
            model_name="course",
            constraint=models.UniqueConstraint(Lower("code"), name="uniq_course_code_global"),
        ),
    ]
