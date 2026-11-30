"""Youth portal API. Staff invite from a participant's page; the youth uses /youth/*."""

from django.db import transaction
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.parsers import MultiPartParser
from rest_framework.permissions import AllowAny, BasePermission
from rest_framework.response import Response
from rest_framework.throttling import BaseThrottle, ScopedRateThrottle
from rest_framework.views import APIView

from apps.api import access
from apps.api.access import HasPermission
from apps.api.downloads import pdf_response, photo_response, read_photo_upload
from apps.participants import services as participants

from . import services
from .models import RegistrationRequest

INVITE, CONTACT = "participants.invite", "participants.view_contact"


def _fail(exc):
    raise serializers.ValidationError({exc.field: [exc.message]}) from exc


def _participant(request, pk):
    p = participants.find_active(pk) if participants.is_visible(request.user, pk) else None
    if p is None:
        raise NotFound
    return p


class InviteSerializer(serializers.Serializer):
    email = serializers.EmailField()


class InviteView(APIView):
    """Staff: invite status, send (or resend) and withdraw. Needs participants.invite."""

    permission_classes = [HasPermission]
    required_permission = {"GET": INVITE, "POST": INVITE, "DELETE": INVITE}

    def _status(self, request, p):
        can_see = access.has_permission(request.user, CONTACT)
        return {
            **services.invite_status(p),
            "emails": participants.email_addresses(p) if can_see else [],
        }

    @extend_schema(operation_id="participants_invite_get", responses={200: dict})
    def get(self, request, pk):
        return Response(self._status(request, _participant(request, pk)))

    @extend_schema(
        operation_id="participants_invite_send", request=InviteSerializer, responses={200: dict}
    )
    def post(self, request, pk):
        p = _participant(request, pk)
        s = InviteSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        if not access.has_permission(request.user, CONTACT):
            raise PermissionDenied
        try:
            services.send_invite(actor=request.user, participant=p, email=s.validated_data["email"])
        except services.PortalError as exc:
            _fail(exc)
        return Response(self._status(request, p))

    @extend_schema(operation_id="participants_invite_withdraw", responses={200: dict})
    def delete(self, request, pk):
        p = _participant(request, pk)
        try:
            services.withdraw_invite(actor=request.user, participant=p)
        except services.PortalError as exc:
            _fail(exc)
        return Response(self._status(request, p))


class _Public(APIView):
    permission_classes = [AllowAny]
    authentication_classes: list = []
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"

    @method_decorator(csrf_protect)
    def dispatch(self, *args, **kwargs):
        return super().dispatch(*args, **kwargs)


class TokenSerializer(serializers.Serializer):
    token = serializers.CharField(max_length=200)


class ActivateSerializer(TokenSerializer):
    password = serializers.CharField(max_length=128, trim_whitespace=False)


class ActivateCheckView(_Public):
    @extend_schema(
        operation_id="youth_activate_check", request=TokenSerializer, responses={204: None}
    )
    def post(self, request):
        s = TokenSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        try:
            services.check_invite(s.validated_data["token"])
        except services.PortalError as exc:
            _fail(exc)
        return Response(status=status.HTTP_204_NO_CONTENT)


class ActivateView(_Public):
    @extend_schema(operation_id="youth_activate", request=ActivateSerializer, responses={204: None})
    def post(self, request):
        s = ActivateSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        try:
            services.activate(**s.validated_data)
        except services.PortalError as exc:
            _fail(exc)
        return Response(status=status.HTTP_204_NO_CONTENT)  # they then sign in as usual


class YouthConsentSerializer(serializers.Serializer):
    version = serializers.CharField(max_length=20)


class _Youth(APIView):
    permission_classes = [HasPermission]
    required_permission = "youth.self_service"

    def run(self, fn, **kwargs):
        try:
            return Response(fn(user=self.request.user, **kwargs))
        except services.PortalError as exc:
            if exc.field == "account":
                raise NotFound from exc
            _fail(exc)


class YouthMeView(_Youth):
    @extend_schema(operation_id="youth_me_get", responses={200: dict})
    def get(self, request):
        return self.run(services.read)


class YouthSubmitView(_Youth):
    """A self-registered youth sends their completed profile for staff review."""

    @extend_schema(operation_id="youth_signup_submit", request=None, responses={200: dict})
    def post(self, request):
        return self.run(services.submit_for_review)


class YouthConsentView(_Youth):
    @extend_schema(
        operation_id="youth_consent", request=YouthConsentSerializer, responses={200: dict}
    )
    def post(self, request):
        s = YouthConsentSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        return self.run(services.give_consent, version=s.validated_data["version"])


class YouthProfileView(_Youth):
    @extend_schema(operation_id="youth_profile_put", request=dict, responses={200: dict})
    def put(self, request):
        s = participants.profile_serializer()(data=request.data)
        s.is_valid(raise_exception=True)
        return self.run(services.write_profile, data=s.validated_data)


class _YouthContactSerializer(serializers.Serializer):
    kind = serializers.ChoiceField(choices=["phone", "email"])
    value = serializers.CharField(max_length=200)
    primary = serializers.BooleanField(default=False)


class _YouthResidenceSerializer(serializers.Serializer):
    county_id = serializers.UUIDField(allow_null=True, required=False)
    sub_county = serializers.CharField(max_length=100, allow_blank=True, required=False)
    ward = serializers.CharField(max_length=100, allow_blank=True, required=False)


class YouthDetailsSerializer(serializers.Serializer):
    """Only what a youth may change. Status, enrollment and the like are staff-only."""

    full_name = serializers.CharField(max_length=200, required=False)
    given_name = serializers.CharField(max_length=100, allow_blank=True, required=False)
    family_name = serializers.CharField(max_length=100, allow_blank=True, required=False)
    other_names = serializers.CharField(max_length=100, allow_blank=True, required=False)
    gender = serializers.ChoiceField(
        choices=[g for g, _ in participants.GENDER_CHOICES], required=False
    )
    date_of_birth = serializers.DateField(allow_null=True, required=False)
    county_id = serializers.UUIDField(allow_null=True, required=False)
    residence = _YouthResidenceSerializer(required=False)
    contacts = _YouthContactSerializer(many=True, max_length=20, required=False)

    def validate_contacts(self, rows):
        for kind in ("phone", "email"):
            if sum(1 for r in rows if r["kind"] == kind and r["primary"]) > 1:
                raise serializers.ValidationError(f"Only one primary {kind} is allowed.")
        return rows


class YouthDetailsView(_Youth):
    @extend_schema(
        operation_id="youth_details_put", request=YouthDetailsSerializer, responses={200: dict}
    )
    def put(self, request):
        s = YouthDetailsSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        return self.run(services.write_details, data=s.validated_data)


class YouthCvView(_Youth):
    @extend_schema(operation_id="youth_cv_get", responses={200: dict})
    def get(self, request):
        return self.run(services.cv)


class YouthCvPdfView(_Youth):
    @extend_schema(operation_id="youth_cv_pdf", responses={200: bytes})
    def get(self, request):
        try:
            data, name = services.cv_pdf(user=request.user)
        except services.PortalError as exc:
            if exc.field == "account":
                raise NotFound from exc
            _fail(exc)
        return pdf_response(data, name)


class YouthPhotoView(_Youth):
    parser_classes = [MultiPartParser]
    required_permission = "youth.self_service"

    def _guard(self, fn, **kwargs):
        try:
            return fn(user=self.request.user, **kwargs)
        except services.PortalError as exc:
            if exc.field == "account":
                raise NotFound from exc
            _fail(exc)

    @extend_schema(operation_id="youth_photo_get", responses={200: bytes})
    def get(self, request):
        return photo_response(self._guard(services.photo))

    @extend_schema(
        operation_id="youth_photo_post",
        request={
            "multipart/form-data": {
                "type": "object",
                "properties": {"photo": {"type": "string", "format": "binary"}},
            }
        },
        responses={204: None},
    )
    def post(self, request):
        self._guard(services.set_photo, raw=read_photo_upload(request))
        return Response(status=status.HTTP_204_NO_CONTENT)

    @extend_schema(operation_id="youth_photo_delete", responses={204: None})
    def delete(self, request):
        self._guard(services.clear_photo)
        return Response(status=status.HTTP_204_NO_CONTENT)


class YouthJourneyView(_Youth):
    @extend_schema(operation_id="youth_journey_get", responses={200: dict})
    def get(self, request):
        return self.run(services.journey)


class YouthOpportunityView(_Youth):
    @extend_schema(operation_id="youth_opportunity_get", responses={200: dict})
    def get(self, request, pk):
        return self.run(services.opportunity, referral_id=pk)


class YouthNoticesView(_Youth):
    @extend_schema(operation_id="youth_notices_get", responses={200: dict})
    def get(self, request):
        return self.run(services.notices)

    @extend_schema(operation_id="youth_notices_seen", request=None, responses={200: dict})
    def post(self, request):
        return self.run(services.mark_notices_seen)


class YouthPlacementView(_Youth):
    @extend_schema(operation_id="youth_placement_get", responses={200: dict})
    def get(self, request):
        return self.run(services.placement)


class ExitFeedbackSerializer(serializers.Serializer):
    rating = serializers.IntegerField(min_value=1, max_value=5)
    comment = serializers.CharField(max_length=1000, allow_blank=True, required=False)


class YouthExitFeedbackView(_Youth):
    @extend_schema(
        operation_id="youth_exit_feedback", request=ExitFeedbackSerializer, responses={201: dict}
    )
    def post(self, request, pk):
        s = ExitFeedbackSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        response = self.run(services.exit_feedback, placement_id=pk, **s.validated_data)
        response.status_code = status.HTTP_201_CREATED
        return response


class JobChangeSerializer(serializers.Serializer):
    note = serializers.CharField(max_length=500, allow_blank=True, required=False)


class YouthJobChangeView(_Youth):
    @extend_schema(
        operation_id="youth_job_change", request=JobChangeSerializer, responses={201: dict}
    )
    def post(self, request):
        s = JobChangeSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        response = self.run(services.report_job_change, **s.validated_data)
        response.status_code = status.HTTP_201_CREATED
        return response


class YouthDisabilitySerializer(serializers.Serializer):
    disability = serializers.ChoiceField(choices=["yes", "no", "not_recorded"])
    description = serializers.CharField(max_length=300, allow_blank=True, required=False)


class YouthDisabilityView(_Youth):
    """The youth's own disability answer: Yes/No with an optional description (NEW-040)."""

    @extend_schema(operation_id="youth_disability_get", responses={200: dict})
    def get(self, request):
        return self.run(services.disability)

    @extend_schema(
        operation_id="youth_disability_set",
        request=YouthDisabilitySerializer,
        responses={200: dict},
    )
    def put(self, request):
        s = YouthDisabilitySerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        return self.run(
            services.disability,
            answer=d["disability"],
            description=d.get("description", ""),
        )


# The skills pick-list a youth uses on their own CV: the staff views, gated by self-service.
YouthSkillSearch, YouthSkillCategories, YouthSkillPopular, YouthSkillAdd = (
    participants.skill_catalogue(
        view="youth.self_service", add="youth.self_service", prefix="youth"
    )
)


# --- self-registration queue (NEW-072) ---------------------------------------------------
# Switched off with the flag `portal.self_registration`: the routes then answer 404.

QUEUE_LIMIT = 200


class FlagGate(BasePermission):
    """With the flag off the route does not exist (404). Put after HasPermission."""

    def has_permission(self, request, view):
        if not participants.flag_enabled(view.required_flag, request.user):
            raise Http404
        return True


def _registration(r):
    return {
        "id": str(r.pk),
        "name": f"{r.given_name} {r.family_name}".strip(),
        "date_of_birth": r.date_of_birth.isoformat(),
        "gender": r.gender,
        "email": r.email,
        "phone": r.phone,
        "programme_code": r.claimed_programme_code,
        "enrollment_no": r.claimed_enrollment_no,
        "email_verified": r.email_verified_at is not None,
        "phone_verified": r.phone_verified_at is not None,
        "status": r.status,
        "status_label": r.get_status_display(),
        # The youth already signs in and fills a draft record of their own (hidden from staff).
        "has_draft": bool(r.participant_id) and r.status in services.REVIEWABLE,
        "submitted_at": r.submitted_at.isoformat() if r.submitted_at else None,
        "possible_duplicate": r.possible_duplicate,
        "reviewed_by": r.reviewed_by.get_username() if r.reviewed_by_id else "",
        "reviewed_at": r.reviewed_at.isoformat() if r.reviewed_at else None,
        "decision_reason": r.decision_reason,
        "created_at": r.created_at.isoformat(),
    }


class RegistrationListView(APIView):
    """Stewards (all-scope roles): the queue of self-registrations and its counts."""

    permission_classes = [HasPermission, FlagGate]
    required_permission = {"GET": "duplicates.review"}
    required_flag = services.REGISTRATION_FLAG

    @extend_schema(operation_id="registrations_list", responses={200: dict})
    def get(self, request):
        q = request.query_params
        qs = services.registration_queue(status=q.get("status", ""), search=q.get("search", ""))
        rows = list(qs.select_related("reviewed_by")[:QUEUE_LIMIT])
        return Response(
            {
                "total": qs.count(),
                "counts": services.registration_counts(),
                "results": [_registration(r) for r in rows],
            }
        )


class RejectSerializer(serializers.Serializer):
    reason = serializers.CharField(allow_blank=True)


class RegistrationRejectView(APIView):
    permission_classes = [HasPermission, FlagGate]
    required_permission = {"POST": "duplicates.review"}
    required_flag = services.REGISTRATION_FLAG

    @extend_schema(
        operation_id="registrations_reject", request=RejectSerializer, responses={200: dict}
    )
    def post(self, request, pk):
        req = get_object_or_404(RegistrationRequest, pk=pk)
        body = RejectSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        try:
            services.reject_registration(
                actor=request.user, req=req, reason=body.validated_data["reason"]
            )
        except services.RegistrationFailure as exc:
            _fail(exc)
        return Response(_registration(req))


class DecisionSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=500)
    participant_id = serializers.UUIDField(required=False)
    confirm_similar = serializers.BooleanField(required=False, default=False)
    cohort_course_id = serializers.UUIDField(required=False, allow_null=True)


class RegistrationMatchesView(APIView):
    """Who already on file looks like this sign-up (only people the officer may see)."""

    permission_classes = [HasPermission, FlagGate]
    required_permission = {"GET": "duplicates.review"}
    required_flag = services.REGISTRATION_FLAG

    @extend_schema(operation_id="registrations_matches", responses={200: dict})
    def get(self, request, pk):
        req = get_object_or_404(RegistrationRequest, pk=pk)
        return Response({"matches": services.registration_matches(actor=request.user, req=req)})


class RegistrationLinkView(APIView):
    permission_classes = [HasPermission, FlagGate]
    required_permission = {"POST": "duplicates.review"}
    required_flag = services.REGISTRATION_FLAG

    @extend_schema(
        operation_id="registrations_link", request=DecisionSerializer, responses={200: dict}
    )
    def post(self, request, pk):
        req = get_object_or_404(RegistrationRequest, pk=pk)
        body = DecisionSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        if not body.validated_data.get("participant_id"):
            raise serializers.ValidationError({"participant_id": ["Choose who to link to."]})
        try:
            services.link_registration(
                actor=request.user, req=req, reason=body.validated_data["reason"],
                participant_id=body.validated_data["participant_id"],
            )  # fmt: skip
        except services.RegistrationFailure as exc:
            _fail(exc)
        return Response(
            {
                **_registration(req),
                "invite": services.invite_registrant(actor=request.user, req=req),
            }
        )


class RegistrationCreateView(APIView):
    """Make a new youth record from the sign-up. Needs the right to add youth."""

    permission_classes = [HasPermission, FlagGate]
    required_permission = {"POST": "participants.edit"}
    required_flag = services.REGISTRATION_FLAG

    @extend_schema(
        operation_id="registrations_create", request=DecisionSerializer, responses={200: dict}
    )
    def post(self, request, pk):
        req = get_object_or_404(RegistrationRequest, pk=pk)
        body = DecisionSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        try:
            services.create_registration(
                actor=request.user, req=req, reason=body.validated_data["reason"],
                confirm_similar=body.validated_data["confirm_similar"],
                cohort_course_id=body.validated_data.get("cohort_course_id"),
            )  # fmt: skip
        except services.RegistrationFailure as exc:
            _fail(exc)
        return Response(
            {
                **_registration(req),
                "invite": services.invite_registrant(actor=request.user, req=req),
            }
        )


class RegistrationOffersView(APIView):
    """Project courses an officer can place an approved youth in."""

    permission_classes = [HasPermission, FlagGate]
    required_permission = {"GET": "participants.edit"}
    required_flag = services.REGISTRATION_FLAG

    @extend_schema(operation_id="registrations_offers", responses={200: list})
    def get(self, request):
        return Response(services.enrolment_options(request.user))


class RegistrationProfileView(APIView):
    """The youth's own profile behind a sign-up, so an officer can look before approving.

    A youth who confirmed their e-mail already fills a draft record (hidden from staff lists);
    this is the one place staff see it. Without a draft the CV is ``null``."""

    permission_classes = [HasPermission, FlagGate]
    required_permission = {"GET": "duplicates.review"}
    required_flag = services.REGISTRATION_FLAG

    @extend_schema(operation_id="registrations_profile", responses={200: dict})
    def get(self, request, pk):
        req = get_object_or_404(RegistrationRequest.objects.select_related("participant"), pk=pk)
        draft = req.participant if req.participant_id else None
        return Response(
            {
                "registration": _registration(req),
                "cv": participants.build_cv(draft) if draft is not None else None,
            }
        )


BULK_LIMIT = 100


class BulkSerializer(serializers.Serializer):
    action = serializers.ChoiceField(choices=["approve", "reject"])
    ids = serializers.ListField(child=serializers.UUIDField(), min_length=1, max_length=BULK_LIMIT)
    reason = serializers.CharField(max_length=500)
    cohort_course_id = serializers.UUIDField(required=False, allow_null=True)


class RegistrationBulkView(APIView):
    """Approve or reject many sign-ups at once. Each one is decided on its own, so one that
    cannot be done (similar records on file, already decided) is reported and skipped.

    Approve makes each a new youth (needs ``participants.edit``) and never overrides the
    similar-records check: those must be opened and decided one by one."""

    permission_classes = [HasPermission, FlagGate]
    required_permission = {"POST": "duplicates.review"}
    required_flag = services.REGISTRATION_FLAG

    @extend_schema(operation_id="registrations_bulk", request=BulkSerializer, responses={200: dict})
    def post(self, request):
        body = BulkSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        data = body.validated_data
        approve = data["action"] == "approve"
        if approve and not access.has_permission(request.user, "participants.edit"):
            raise PermissionDenied("You may not add youth, so you cannot approve sign-ups.")
        found = {r.pk: r for r in RegistrationRequest.objects.filter(pk__in=data["ids"])}
        results = []
        for pk in dict.fromkeys(data["ids"]):
            req = found.get(pk)
            if req is None:
                results.append({"id": str(pk), "name": "", "ok": False, "message": "Not found."})
                continue
            row = {"id": str(pk), "name": f"{req.given_name} {req.family_name}".strip()}
            try:
                # Each sign-up on its own: one that fails leaves the others as decided.
                with transaction.atomic():
                    self._decide(request.user, req, approve, data, row)
            except services.RegistrationFailure as exc:
                row.update(ok=False, message=exc.message)
            if approve and row["ok"]:  # same invite as approving one by one
                row["invite"] = services.invite_registrant(actor=request.user, req=req)
            results.append(row)
        done = sum(1 for r in results if r["ok"])
        return Response({"done": done, "failed": len(results) - done, "results": results})

    @staticmethod
    def _decide(actor, req, approve, data, row):
        if approve:
            services.create_registration(
                actor=actor,
                req=req,
                reason=data["reason"],
                cohort_course_id=data.get("cohort_course_id"),
            )
            row.update(ok=True, message="Approved.")
        else:
            services.reject_registration(actor=actor, req=req, reason=data["reason"])
            row.update(ok=True, message="Rejected.")


class RegistrationDetailView(APIView):
    """Administrators delete a rejected or expired request."""

    permission_classes = [HasPermission, FlagGate]
    required_permission = {"DELETE": "config.manage"}
    required_flag = services.REGISTRATION_FLAG

    @extend_schema(operation_id="registrations_delete", responses={204: None})
    def delete(self, request, pk):
        req = get_object_or_404(RegistrationRequest, pk=pk)
        try:
            services.delete_registration(actor=request.user, req=req)
        except services.RegistrationFailure as exc:
            _fail(exc)
        return Response(status=status.HTTP_204_NO_CONTENT)


# --- public sign-up (NEW-045) ----------------------------------------------------------------

GENERIC_REPLY = {
    "detail": "Thank you. If the details can be used, we have sent a link to confirm your e-mail."
}


class RegistrationPublic(_Public):
    """Unauthenticated, rate-limited per IP and flag-gated: 404 while sign-up is off."""

    throttle_scope = "register"

    def initial(self, request, *args, **kwargs):
        if not participants.flag_enabled(services.REGISTRATION_FLAG):
            raise Http404
        super().initial(request, *args, **kwargs)


class RegisterSerializer(serializers.Serializer):
    given_name = serializers.CharField(max_length=100)
    family_name = serializers.CharField(max_length=100)
    date_of_birth = serializers.DateField()
    gender = serializers.CharField(max_length=20, required=False, allow_blank=True)
    email = serializers.EmailField()
    phone = serializers.CharField(max_length=20, required=False, allow_blank=True)
    programme_code = serializers.CharField(max_length=40, required=False, allow_blank=True)
    enrollment_no = serializers.CharField(max_length=60, required=False, allow_blank=True)
    consent = serializers.BooleanField()


class RegisterView(RegistrationPublic):
    @extend_schema(
        operation_id="registrations_submit", request=RegisterSerializer, responses={202: dict}
    )
    def post(self, request):
        s = RegisterSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        data = dict(s.validated_data)
        if not data.pop("consent"):
            raise serializers.ValidationError({"consent": ["You need to agree to continue."]})
        ip = BaseThrottle().get_ident(request)
        services.submit_registration(ip=ip, **data)
        return Response(GENERIC_REPLY, status=status.HTTP_202_ACCEPTED)


class RegisterVerifySerializer(TokenSerializer):
    password = serializers.CharField(
        max_length=128, trim_whitespace=False, required=False, allow_blank=True
    )


class RegisterVerifyCheckView(RegistrationPublic):
    @extend_schema(
        operation_id="registrations_verify_check", request=TokenSerializer, responses={200: dict}
    )
    def post(self, request):
        s = TokenSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        try:
            return Response(services.check_verification(s.validated_data["token"]))
        except services.RegistrationFailure as exc:
            _fail(exc)


class RegisterVerifyView(RegistrationPublic):
    """Confirm the e-mail and, with a password, open the youth's account at once."""

    @extend_schema(
        operation_id="registrations_verify", request=RegisterVerifySerializer,
        responses={200: dict},
    )  # fmt: skip
    def post(self, request):
        s = RegisterVerifySerializer(data=request.data)
        s.is_valid(raise_exception=True)
        try:
            out = services.verify_registration(
                s.validated_data["token"], s.validated_data.get("password", "")
            )
        except services.RegistrationFailure as exc:
            _fail(exc)
        return Response(out)
