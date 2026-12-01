from django.urls import path

from . import views as v

urlpatterns = [
    path("opportunities/<uuid:pk>/suggestions", v.OpportunitySuggestionsView.as_view()),
    path("referrals/<uuid:pk>/fit", v.ReferralFitView.as_view()),
    path("employer/referrals/<uuid:pk>/why", v.EmployerReferralFitView.as_view()),
    path("employers/<uuid:pk>/evidence", v.EmployerEvidenceView.as_view()),
    path("participants/<uuid:pk>/availability", v.ParticipantAvailabilityView.as_view()),
    path(
        "participants/<uuid:pk>/contact-verification",
        v.ParticipantContactVerificationView.as_view(),
    ),
    path("contact-verification/flag-unverified", v.FlagUnverifiedView.as_view()),
    path("participants/<uuid:pk>/assessments", v.ParticipantAssessmentsView.as_view()),
    path("participants/<uuid:pk>/assessments/draft", v.ParticipantAssessmentDraftView.as_view()),
    path("participants/<uuid:pk>/assessments/submit", v.ParticipantAssessmentSubmitView.as_view()),
    path("assessments/<uuid:pk>/correct", v.AssessmentCorrectView.as_view()),
    path("youth/availability", v.YouthAvailabilityView.as_view()),
    path("support/queue", v.SupportQueueView.as_view()),
    path("participants/<uuid:pk>/support", v.ParticipantSupportView.as_view()),
    path("participants/<uuid:pk>/support-review", v.SupportReviewView.as_view()),
    path("rules", v.RuleSetListView.as_view()),
    path("rules/settings", v.RuleSettingsView.as_view()),
    path("rules/operators", v.OperatorListView.as_view()),
    path("rules/<uuid:pk>", v.RuleSetDetailView.as_view()),
    path("rules/versions/<uuid:pk>", v.RuleVersionView.as_view()),
    path("rules/versions/<uuid:pk>/clone", v.RuleVersionCloneView.as_view()),
    path("rules/versions/<uuid:pk>/submit", v.RuleVersionSubmitView.as_view()),
    path("rules/versions/<uuid:pk>/return", v.RuleVersionReturnView.as_view()),
    path("rules/versions/<uuid:pk>/approve", v.RuleVersionApproveView.as_view()),
    path("rules/versions/<uuid:pk>/activate", v.RuleVersionActivateView.as_view()),
    path("rules/versions/<uuid:pk>/deactivate", v.RuleVersionDeactivateView.as_view()),
    path("rules/versions/<uuid:pk>/review", v.RuleVersionReviewView.as_view()),
    path("rules/versions/<uuid:pk>/history", v.RuleVersionHistoryView.as_view()),
]
