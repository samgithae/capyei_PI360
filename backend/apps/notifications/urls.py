from django.urls import path

from . import views as v

urlpatterns = [
    path("notifications", v.NotificationsView.as_view()),
    path("notifications/preferences", v.PreferencesView.as_view()),
    path("notifications/read", v.NotificationsReadView.as_view()),
]
