from django.urls import path

from . import views

urlpatterns = [
    path("participants/<uuid:pk>/invite", views.InviteView.as_view()),
    path("registrations/submit", views.RegisterView.as_view()),
    path("registrations/verify", views.RegisterVerifyView.as_view()),
    path("registrations", views.RegistrationListView.as_view()),
    path("registrations/<uuid:pk>", views.RegistrationDetailView.as_view()),
    path("registrations/<uuid:pk>/reject", views.RegistrationRejectView.as_view()),
    path("registrations/<uuid:pk>/matches", views.RegistrationMatchesView.as_view()),
    path("registrations/<uuid:pk>/link", views.RegistrationLinkView.as_view()),
    path("registrations/<uuid:pk>/create", views.RegistrationCreateView.as_view()),
    path("youth/activate/check", views.ActivateCheckView.as_view()),
    path("youth/activate", views.ActivateView.as_view()),
    path("youth/me", views.YouthMeView.as_view()),
    path("youth/consent", views.YouthConsentView.as_view()),
    path("youth/profile", views.YouthProfileView.as_view()),
    path("youth/skills", views.YouthSkillSearch.as_view()),
    path("youth/skills/categories", views.YouthSkillCategories.as_view()),
    path("youth/skills/popular", views.YouthSkillPopular.as_view()),
    path("youth/skills/add", views.YouthSkillAdd.as_view()),
    path("youth/cv", views.YouthCvView.as_view()),
    path("youth/cv.pdf", views.YouthCvPdfView.as_view()),
    path("youth/photo", views.YouthPhotoView.as_view()),
    path("youth/details", views.YouthDetailsView.as_view()),
    path("youth/notices", views.YouthNoticesView.as_view()),
    path("youth/placement", views.YouthPlacementView.as_view()),
    path("youth/placement/<uuid:pk>/exit-feedback", views.YouthExitFeedbackView.as_view()),
    path("youth/job-change", views.YouthJobChangeView.as_view()),
    path("youth/journey", views.YouthJourneyView.as_view()),
    path("youth/opportunities/<uuid:pk>", views.YouthOpportunityView.as_view()),
]
