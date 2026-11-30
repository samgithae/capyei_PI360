from apps.api import access

from .models import ImportBatch


def lines(user):
    if not access.has_permission(user, "imports.commit"):
        return []
    n = ImportBatch.objects.filter(status=ImportBatch.VALIDATED).count()
    return [("{n} import waiting for approval", "{n} imports waiting for approval", n)]
