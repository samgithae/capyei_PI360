"""Employer registry (T-044, FR-11): employers and their contacts.

Counties and sectors ("Industry / Sector" on screen) are many-to-many links to configuration
ids, so renames never break links and an employer can work in several counties and industries.
Sub-county stays text (D-049). Employers are deactivated, never deleted (the one exception:
reversing a steward's cluster decision removes the employers it created, if still unused)."""

import uuid

from django.conf import settings
from django.db import models

from apps.configuration.services import normalise


class Employer(models.Model):
    ACTIVE, INACTIVE, PROSPECT, SUSPENDED = "active", "inactive", "prospect", "suspended"
    STATUSES = [(s, s.capitalize()) for s in (ACTIVE, INACTIVE, PROSPECT, SUSPENDED)]
    # Employers in these states get no suggestions, no new or opened opportunities and no portal.
    BLOCKED = (INACTIVE, SUSPENDED)

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=200)
    name_normalised = models.CharField(max_length=200, editable=False, db_index=True)
    sectors = models.ManyToManyField(
        "configuration.Sector", through="EmployerSector", blank=True, related_name="+"
    )
    counties = models.ManyToManyField(
        "configuration.County", through="EmployerCounty", blank=True, related_name="+"
    )
    sub_county = models.CharField(max_length=100, blank=True)
    address = models.CharField(max_length=200, blank=True)
    website = models.CharField(max_length=200, blank=True)
    description = models.TextField(blank=True)  # a short "about us", written by the company
    status = models.CharField(max_length=10, choices=STATUSES, default=ACTIVE)
    # NEW-029: a flag only. Staff see a warning beside suggestions; nothing is excluded by it.
    under_investigation = models.BooleanField(default=False)
    investigation_note = models.CharField(max_length=300, blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    archived_at = models.DateTimeField(null=True, blank=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        self.name_normalised = normalise(self.name)
        super().save(*args, **kwargs)


class EmployerLogo(models.Model):
    """The company's logo: one small image per employer, kept in the database so it is served only
    to signed-in people (never as a public file). Resized and re-encoded on upload."""

    employer = models.OneToOneField(Employer, on_delete=models.CASCADE, related_name="logo")
    content = models.BinaryField()
    content_type = models.CharField(max_length=20, default="image/png")
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"logo:{self.employer_id}"


class EmployerContact(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    employer = models.ForeignKey(Employer, on_delete=models.CASCADE, related_name="contacts")
    name = models.CharField(max_length=150)
    role = models.CharField(max_length=100, blank=True)
    email = models.CharField(max_length=200, blank=True)
    phone = models.CharField(max_length=50, blank=True)
    is_primary = models.BooleanField(default=False)

    class Meta:
        ordering = ["-is_primary", "name"]
        constraints = [
            models.UniqueConstraint(
                fields=["employer"],
                condition=models.Q(is_primary=True),
                name="one_primary_contact_per_employer",
            )
        ]

    def __str__(self):
        return self.name


class EmployerFeedback(models.Model):
    """One piece of feedback an officer logged about an employer (Module C, D-013).

    It always names where it came from (a call, a visit, an e-mail, a meeting) and who gave it, so
    nothing unsourced is ever counted. The rating is a number the officer enters; the system
    never works one out."""

    EMPLOYER, YOUTH = "employer", "youth"
    PARTIES = [(EMPLOYER, "The employer"), (YOUTH, "A young person placed there")]
    CALL, VISIT, EMAIL, MEETING = "call", "visit", "email", "meeting"
    # The exit form is not an officer's choice: the system writes it when exit feedback is given.
    EXIT_FORM = "exit_form"
    SOURCES = [
        (CALL, "Phone call"),
        (VISIT, "Visit"),
        (EMAIL, "E-mail"),
        (MEETING, "Meeting"),
        (EXIT_FORM, "Exit feedback form"),
    ]
    OFFICER_SOURCES = SOURCES[:4]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    employer = models.ForeignKey(Employer, on_delete=models.CASCADE, related_name="feedback")
    party = models.CharField(max_length=10, choices=PARTIES)
    source = models.CharField(max_length=10, choices=SOURCES)
    rating = models.PositiveSmallIntegerField()  # 1 (poor) to 5 (very good)
    note = models.CharField(max_length=1000, blank=True)
    given_on = models.DateField()
    # NEW-026. All additive: rows logged before it keep their defaults and count as before.
    placement_id = models.UUIDField(null=True, blank=True)  # a plain id, not a cross-app FK
    GENERAL, PLACEMENT = "general", "placement"
    KINDS = [(GENERAL, "About the employer"), (PLACEMENT, "About one placement")]
    kind = models.CharField(max_length=10, choices=KINDS, default=GENERAL)
    channel = models.CharField(max_length=30, blank=True)
    INCLUDED, EXCLUDED = "included", "excluded"
    REVIEW_STATUSES = [(INCLUDED, "Counted"), (EXCLUDED, "Left out of the counts")]
    review_status = models.CharField(max_length=10, choices=REVIEW_STATUSES, default=INCLUDED)
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-given_on", "-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(rating__gte=1, rating__lte=5), name="employer_feedback_rating"
            )
        ]

    def __str__(self):
        return f"{self.employer_id} {self.rating}/5 ({self.source})"


class FeedbackCriterion(models.Model):
    """One thing an employer is rated on (NEW-026). The list is working data that administrators
    can change; it is not an approved CAP-YEI list while D-077 is open."""

    code = models.SlugField(max_length=40, unique=True)
    name = models.CharField(max_length=80)
    position = models.PositiveSmallIntegerField(default=0)
    active = models.BooleanField(default=True)

    class Meta:
        ordering = ["position", "name"]
        verbose_name_plural = "feedback criteria"

    def __str__(self):
        return self.name


class EmployerFeedbackScore(models.Model):
    """A 1 to 5 score for one criterion within one piece of feedback."""

    feedback = models.ForeignKey(EmployerFeedback, on_delete=models.CASCADE, related_name="scores")
    criterion = models.ForeignKey(FeedbackCriterion, on_delete=models.PROTECT, related_name="+")
    score = models.PositiveSmallIntegerField()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["feedback", "criterion"], name="feedback_score_once"),
            models.CheckConstraint(
                condition=models.Q(score__gte=1, score__lte=5), name="feedback_score_1_5"
            ),
        ]

    def __str__(self):
        return f"{self.criterion_id}: {self.score}"


class Opportunity(models.Model):
    """A job, internship or apprenticeship an employer offers (FR-12, FR-13).

    Lifecycle (D-008/D-010 pending, so draft is an assumption): draft -> open -> closed or
    expired; closed and expired can be reopened with a future closing date. Closed and expired
    opportunities accept no new referrals."""

    DRAFT, OPEN, CLOSED, EXPIRED = "draft", "open", "closed", "expired"
    STATUSES = [(s, s.capitalize()) for s in (DRAFT, OPEN, CLOSED, EXPIRED)]
    TRANSITIONS = {
        DRAFT: {OPEN},
        OPEN: {CLOSED, EXPIRED},
        CLOSED: {OPEN},
        EXPIRED: {OPEN},
    }
    TYPES = [(t, t.capitalize()) for t in ("job", "internship", "apprenticeship", "other")]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    employer = models.ForeignKey(Employer, on_delete=models.PROTECT, related_name="opportunities")
    title = models.CharField(max_length=200)
    kind = models.CharField(max_length=14, choices=TYPES, default="job")
    # Subsets of the employer's counties and sectors, enforced in services (not only in the UI).
    sectors = models.ManyToManyField(
        "configuration.Sector", through="OpportunitySector", blank=True, related_name="+"
    )
    counties = models.ManyToManyField(
        "configuration.County", through="OpportunityCounty", blank=True, related_name="+"
    )
    location = models.CharField(max_length=200, blank=True)
    positions = models.PositiveIntegerField(default=1)
    description = models.TextField(blank=True)
    start_date = models.DateField(null=True, blank=True)
    closing_date = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=10, choices=STATUSES, default=DRAFT, db_index=True)
    # Employer portal: a company that may not publish on its own asks PI staff to open the
    # opportunity. Staff approve (open it) or decline with a reason the company can read.
    publish_requested_at = models.DateTimeField(null=True, blank=True, db_index=True)
    publish_requested_by = models.CharField(max_length=150, blank=True)
    publish_declined_at = models.DateTimeField(null=True, blank=True)
    publish_declined_reason = models.CharField(max_length=500, blank=True)
    archived_at = models.DateTimeField(null=True, blank=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.title


class EmployerCounty(models.Model):
    """One county an employer operates in. PROTECT keeps a county from vanishing under its links."""

    employer = models.ForeignKey(Employer, on_delete=models.CASCADE, related_name="+")
    county = models.ForeignKey("configuration.County", on_delete=models.PROTECT, related_name="+")

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["employer", "county"], name="uniq_employer_county")
        ]

    def __str__(self):
        return f"{self.employer_id} / {self.county_id}"


class EmployerSector(models.Model):
    """One industry / sector an employer works in."""

    employer = models.ForeignKey(Employer, on_delete=models.CASCADE, related_name="+")
    sector = models.ForeignKey("configuration.Sector", on_delete=models.PROTECT, related_name="+")

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["employer", "sector"], name="uniq_employer_sector")
        ]

    def __str__(self):
        return f"{self.employer_id} / {self.sector_id}"


class OpportunityCounty(models.Model):
    opportunity = models.ForeignKey("Opportunity", on_delete=models.CASCADE, related_name="+")
    county = models.ForeignKey("configuration.County", on_delete=models.PROTECT, related_name="+")

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["opportunity", "county"], name="uniq_opportunity_county"
            )
        ]

    def __str__(self):
        return f"{self.opportunity_id} / {self.county_id}"


class OpportunitySector(models.Model):
    opportunity = models.ForeignKey("Opportunity", on_delete=models.CASCADE, related_name="+")
    sector = models.ForeignKey("configuration.Sector", on_delete=models.PROTECT, related_name="+")

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["opportunity", "sector"], name="uniq_opportunity_sector"
            )
        ]

    def __str__(self):
        return f"{self.opportunity_id} / {self.sector_id}"


class OpportunityRequirement(models.Model):
    """One condition of an opportunity: mandatory eligibility or preferred factor (FR-14)."""

    FACTORS = [
        (f, f.capitalize())
        for f in ("skill", "qualification", "experience", "location", "availability", "other")
    ]
    # Factors the rules can compare, and which typed value each one reads.
    TYPED = {
        "skill": ("skill",),
        "qualification": ("qualification_level", "min_grade"),
        "experience": ("min_months",),
        "availability": ("needed_by", "work_pattern"),
    }

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    opportunity = models.ForeignKey(
        Opportunity, on_delete=models.CASCADE, related_name="requirements"
    )
    factor = models.CharField(max_length=14, choices=FACTORS)
    description = models.CharField(max_length=300)
    is_mandatory = models.BooleanField(default=False)
    # Typed values, so the rules can compare them with a youth's recorded facts. Empty on older
    # free-text requirements, which the screen marks "needs structuring".
    qualification_level = models.ForeignKey(
        "configuration.QualificationLevel", null=True, blank=True,
        on_delete=models.PROTECT, related_name="+",
    )  # fmt: skip
    # Lowest grade accepted at that level ("C or above"); empty means any grade.
    min_grade = models.ForeignKey(
        "configuration.QualificationGrade", null=True, blank=True,
        on_delete=models.PROTECT, related_name="+",
    )  # fmt: skip
    skill = models.ForeignKey(
        "configuration.Skill", null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    min_months = models.PositiveIntegerField(null=True, blank=True)
    needed_by = models.DateField(null=True, blank=True)
    work_pattern = models.CharField(max_length=20, blank=True)

    class Meta:
        ordering = ["-is_mandatory", "factor", "description"]

    def __str__(self):
        return f"{self.factor}: {self.description}"

    @property
    def needs_structuring(self):
        fields = self.TYPED.get(self.factor)
        return bool(fields) and not any(getattr(self, f) not in (None, "") for f in fields)


class ClusterDecision(models.Model):
    """A steward's decision about one group of source spellings (T-087 stage B, doc 15 §8).

    Grouping only suggests; nothing is merged until a steward decides (R-23). A decision can be
    reversed: its aliases are removed and any employers it created are deleted, provided nothing
    else has started to use them."""

    LINK, CREATE, APART = "link", "create", "apart"
    ACTIONS = [(LINK, "Link to an existing employer"), (CREATE, "Create one new employer"),
               (APART, "Keep apart: one new employer per spelling")]  # fmt: skip

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    key = models.CharField(max_length=200, db_index=True)
    action = models.CharField(max_length=6, choices=ACTIONS)
    spellings = models.JSONField(default=list)
    created_employers = models.JSONField(default=list)  # employer ids this decision made
    source = models.CharField(max_length=100, blank=True)  # e.g. the import batch id
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT, related_name="+"
    )
    decided_at = models.DateTimeField(auto_now_add=True)
    reversed_at = models.DateTimeField(null=True, blank=True)
    reversed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )

    class Meta:
        ordering = ["-decided_at"]

    def __str__(self):
        return f"{self.action}: {self.key}"


class EmployerAlias(models.Model):
    """One source spelling of an employer's name. Every spelling is kept (doc 14 §5.3)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    employer = models.ForeignKey(Employer, on_delete=models.CASCADE, related_name="aliases")
    source_name = models.CharField(max_length=200, unique=True)
    name_key = models.CharField(max_length=200, db_index=True)
    decision = models.ForeignKey(
        ClusterDecision, null=True, blank=True, on_delete=models.SET_NULL, related_name="aliases"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.source_name


class EmployerReview(models.Model):
    """A review the nightly check opened because recent ratings of an employer are low (NEW-028).

    It only asks an administrator to look: nothing is suspended and no employer is changed. The
    outcome is Monitor or Ignore (D-078) and needs a reason. A closed row is never edited, so the
    rows for one employer are its history; at most one is open at a time."""

    OPEN, CLOSED = "open", "closed"
    MONITOR, IGNORE = "monitor", "ignore"
    OUTCOMES = [(MONITOR, "Monitor"), (IGNORE, "Ignore")]
    # Why it opened. Codes only; the wording lives in services.REVIEW_REASONS.
    LOW_AVERAGE, VERY_POOR = "low_average", "very_poor"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    employer = models.ForeignKey(Employer, on_delete=models.CASCADE, related_name="reviews")
    opened_on = models.DateField()
    reasons = models.JSONField(default=list)
    ratings_count = models.PositiveIntegerField(default=0)
    status = models.CharField(max_length=6, default=OPEN)
    outcome = models.CharField(max_length=7, choices=OUTCOMES, blank=True)
    reason = models.CharField(max_length=500, blank=True)
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="+",
    )  # fmt: skip
    decided_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-opened_on", "-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["employer"],
                condition=models.Q(status="open"),
                name="employer_one_open_review",
            )
        ]

    def __str__(self):
        return f"Review of {self.employer_id} opened {self.opened_on}"
