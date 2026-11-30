"""Rule sets and their versions (T-047, doc 07 §2). A rule set is one configurable piece of a
module ("compatibility-default" in Module B). Each change to it is a new version.

A version's definition can be edited only while it is a draft. Once it leaves draft the model
refuses the change (``Immutable``), so a result can always be reproduced from its version."""

import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q


class Immutable(Exception):
    pass


class RuleSet(models.Model):
    MODULES = [
        ("A", "Module A: placement support priority"),
        ("B", "Module B: opportunity compatibility"),
        ("C", "Module C: employer reliability"),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    module = models.CharField(max_length=1, choices=MODULES)
    code = models.SlugField(max_length=60, unique=True)
    name = models.CharField(max_length=120)
    purpose = models.TextField(blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="+",
    )  # fmt: skip
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["module", "name"]

    def __str__(self):
        return self.code


class RuleVersionQuerySet(models.QuerySet):
    """Bulk update and delete would skip the model's own guard, so refuse them here too."""

    def update(self, **kwargs):
        frozen = RuleVersion.FROZEN & set(kwargs)
        if frozen and self.exclude(status=RuleVersion.DRAFT).exists():
            raise Immutable("Only a draft rule version can be changed.")
        if kwargs.get("status") in RuleVersion.BEFORE_ACTIVE and (
            self.filter(status__in=RuleVersion.WENT_LIVE).exists()
        ):
            raise Immutable("A version that has been active cannot go back to draft.")
        return super().update(**kwargs)

    def delete(self):
        if self.exclude(status=RuleVersion.DRAFT).exists():
            raise Immutable("Only a draft rule version can be discarded.")
        return super().delete()


class RuleVersion(models.Model):
    DRAFT, IN_REVIEW, APPROVED, ACTIVE, RETIRED = (
        "draft", "in_review", "approved", "active", "retired"
    )  # fmt: skip
    STATUSES = [
        (DRAFT, "Draft"),
        (IN_REVIEW, "In review"),
        (APPROVED, "Approved"),
        (ACTIVE, "Active"),
        (RETIRED, "Retired"),
    ]
    BEFORE_ACTIVE = frozenset({DRAFT, IN_REVIEW, APPROVED})
    WENT_LIVE = frozenset({ACTIVE, RETIRED})
    # Fields that describe what the rule *is*. They freeze when the version leaves draft.
    FROZEN = frozenset({"definition", "rule_set", "rule_set_id", "number"})

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    rule_set = models.ForeignKey(RuleSet, on_delete=models.PROTECT, related_name="versions")
    number = models.PositiveIntegerField()
    status = models.CharField(max_length=10, choices=STATUSES, default=DRAFT, db_index=True)
    definition = models.JSONField(default=dict)  # factors and parameters (pi360_rules)
    change_notes = models.TextField(blank=True)
    cloned_from = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    # The version this one replaced when it was activated; the fallback on deactivation.
    replaced = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="+",
    )  # fmt: skip
    submitted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="+",
    )  # fmt: skip
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="+",
    )  # fmt: skip
    activated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="+",
    )  # fmt: skip
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    effective_from = models.DateTimeField(null=True, blank=True)  # set on activation
    retired_at = models.DateTimeField(null=True, blank=True)
    used_at = models.DateTimeField(null=True, blank=True)  # first time a result used it
    # Last time an approver looked at the version in force and kept it as it is (D-009).
    reviewed_at = models.DateTimeField(null=True, blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="+",
    )  # fmt: skip

    objects = RuleVersionQuerySet.as_manager()

    class Meta:
        ordering = ["rule_set", "-number"]
        constraints = [
            models.UniqueConstraint(fields=["rule_set", "number"], name="uniq_rule_version_no"),
            # The database itself refuses a second active version of the same rule set.
            models.UniqueConstraint(
                fields=["rule_set"], condition=Q(status="active"), name="uniq_active_rule_version"
            ),
        ]

    def __str__(self):
        return f"{self.rule_set_id} v{self.number} ({self.status})"

    def save(self, *args, **kwargs):
        if not self._state.adding:
            stored = (
                type(self)._base_manager.filter(pk=self.pk)
                .values("status", "definition", "rule_set_id", "number")
                .first()
            )  # fmt: skip
            if stored and stored["status"] != self.DRAFT:
                now = (self.definition, self.rule_set_id, self.number)
                if now != (stored["definition"], stored["rule_set_id"], stored["number"]):
                    raise Immutable("Only a draft rule version can be changed.")
            if stored and stored["status"] in self.WENT_LIVE and self.status in self.BEFORE_ACTIVE:
                raise Immutable("A version that has been active cannot go back to draft.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        if self.status != self.DRAFT:
            raise Immutable("Only a draft rule version can be discarded.")
        return super().delete(*args, **kwargs)


class RuleSetting(models.Model):
    """One number an administrator has changed from its default (``settings_registry``).
    A key with no row simply uses the default, so a fresh install needs no setup."""

    key = models.CharField(max_length=60, primary_key=True)
    value = models.DecimalField(max_digits=10, decimal_places=2)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="+",
    )  # fmt: skip
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.key}={self.value}"


class SupportReview(models.Model):
    """An officer looked at a flagged youth. It pauses the flag for a while (a setting) so the
    queue shows what still needs attention. Append-only in practice: a new review is a new row."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    participant = models.ForeignKey(
        "participants.Participant", on_delete=models.CASCADE, related_name="+"
    )
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="+",
    )  # fmt: skip
    outcome = models.CharField(max_length=20)  # one of services.REVIEW_OUTCOMES
    note = models.CharField(max_length=500, blank=True)
    flags = models.JSONField(default=list)  # the flag codes shown when it was reviewed
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["participant", "-created_at"])]

    def __str__(self):
        return f"review:{self.participant_id}:{self.outcome}"


class Availability(models.Model):
    """Whether a youth is open for opportunities (D-073). Only an explicit choice is stored. A
    youth with no row follows the default: open. Being placed in a job closes it (source
    "placement"); the youth turns it back on themselves. The latest change wins and says who made
    it and why. It never expires; old choices are reported instead."""

    YOUTH, OFFICER, PLACEMENT = "youth", "officer", "placement"
    SOURCES = [(YOUTH, "The youth"), (OFFICER, "An officer"), (PLACEMENT, "Placed in a job")]

    participant_id = models.UUIDField(primary_key=True)  # by id: Participants owns the youth
    open = models.BooleanField()
    set_by = models.CharField(max_length=9, choices=SOURCES)
    set_by_user = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    reason = models.CharField(max_length=300, blank=True)
    set_at = models.DateTimeField()

    def __str__(self):
        return f"{self.participant_id}: {'open' if self.open else 'closed'}"


class Assessment(models.Model):
    """A trainer competency assessment of one youth (D-074, D-075). Draft while being filled in,
    submitted once it counts, superseded when a correction replaces it. A submitted assessment is
    never edited: a correction is a new row that points back at the one it replaces."""

    DRAFT, SUBMITTED, SUPERSEDED = "draft", "submitted", "superseded"
    STATUSES = [(DRAFT, "Draft"), (SUBMITTED, "Submitted"), (SUPERSEDED, "Superseded")]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    participant_id = models.UUIDField(db_index=True)  # by id: Participants owns the youth
    template = models.CharField(max_length=20)
    round = models.PositiveIntegerField(default=0)  # set on submit; a correction keeps it
    status = models.CharField(max_length=10, choices=STATUSES, default=DRAFT)
    assessed_on = models.DateField()
    assessor = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+"
    )
    comment = models.TextField(blank=True)  # staff only; a youth never sees it
    supersedes = models.OneToOneField(
        "self", null=True, blank=True, on_delete=models.SET_NULL, related_name="replaced_by"
    )
    reason = models.CharField(max_length=300, blank=True)  # why a correction was made
    submitted_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-assessed_on", "-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["participant_id"],
                condition=Q(status="draft"),
                name="one_draft_assessment_per_youth",
            )
        ]

    def __str__(self):
        return f"assessment:{self.participant_id}:{self.status}"


class AssessmentScore(models.Model):
    assessment = models.ForeignKey(Assessment, on_delete=models.CASCADE, related_name="scores")
    criterion = models.CharField(max_length=40)
    value = models.PositiveSmallIntegerField()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["assessment", "criterion"], name="one_score_per_criterion"
            ),
            models.CheckConstraint(
                condition=Q(value__gte=1, value__lte=5), name="score_between_1_and_5"
            ),
        ]

    def __str__(self):
        return f"{self.criterion}={self.value}"


class ContactVerification(models.Model):
    """An officer recorded that a youth's contact was checked (for example by calling them).
    Other proof of a verified e-mail is not copied here: it is read from the sign-up the youth
    confirmed or the portal account they activated, so there is one source of truth for each."""

    EMAIL = "email"
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    participant_id = models.UUIDField(db_index=True)
    kind = models.CharField(max_length=8, default=EMAIL)
    verified_at = models.DateTimeField()
    verified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    note = models.CharField(max_length=300)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["participant_id", "kind"], name="one_verification_per_contact_kind"
            )
        ]

    def __str__(self):
        return f"{self.participant_id}:{self.kind}"
