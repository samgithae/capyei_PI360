from django.conf import settings
from django.db import models


class Notification(models.Model):
    """One thing a staff member should look at. It holds a title (a youth's name at most) and a
    link, never notes, comments, disability or contact details. Kept 30 days, then deleted."""

    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+"
    )
    kind = models.CharField(max_length=40)
    title = models.CharField(max_length=200)
    link = models.CharField(max_length=200)
    group_key = models.CharField(max_length=120, blank=True)
    urgent = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["recipient", "read_at"])]

    def __str__(self):
        return f"{self.kind}: {self.title}"


class DigestRun(models.Model):
    """One row per user per day, so a restart or a second run never sends the digest twice.
    It keeps the counts text only, never names."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    run_date = models.DateField()
    lines = models.JSONField(default=list)
    emailed = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "run_date"], name="one_digest_a_day")
        ]

    def __str__(self):
        return f"digest {self.run_date} user {self.user_id}"


class Preference(models.Model):
    """What one person chooses to see. Groups they switch off stop appearing in the bell;
    urgent items and security items always do. ``digest_email`` only controls the 06:00 e-mail."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+"
    )
    muted_groups = models.JSONField(default=list)
    digest_email = models.BooleanField(default=True)

    def __str__(self):
        return f"Preferences of user {self.user_id}"
