from django.apps import AppConfig


class IntelligenceConfig(AppConfig):
    name = "apps.intelligence"
    label = "intelligence"
    verbose_name = "Intelligence services"

    def ready(self):
        from apps.api import tunables

        from .services import setting

        tunables.register(setting)
