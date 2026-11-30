from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from . import services


class ReadSerializer(serializers.Serializer):
    ids = serializers.ListField(child=serializers.IntegerField(), required=False)


class NotificationsView(APIView):
    permission_classes = [IsAuthenticated]  # each person sees only their own

    @extend_schema(operation_id="notifications_list", responses={200: dict})
    def get(self, request):
        return Response(services.summary(request.user))


class PreferencesSerializer(serializers.Serializer):
    muted_groups = serializers.ListField(child=serializers.CharField(), required=False)
    digest_email = serializers.BooleanField(required=False)


class PreferencesView(APIView):
    permission_classes = [IsAuthenticated]  # each person changes only their own

    @extend_schema(operation_id="notification_preferences_get", responses={200: dict})
    def get(self, request):
        return Response(services.preferences(request.user))

    @extend_schema(
        operation_id="notification_preferences_put",
        request=PreferencesSerializer,
        responses={200: dict},
    )
    def put(self, request):
        s = PreferencesSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        return Response(services.set_preferences(request.user, **s.validated_data))


class NotificationsReadView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(operation_id="notifications_read", request=ReadSerializer, responses={200: dict})
    def post(self, request):
        s = ReadSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        services.mark_read(request.user, s.validated_data.get("ids"))
        return Response(services.summary(request.user))
