from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.shortcuts import render, get_object_or_404
from django.views.decorators.csrf import ensure_csrf_cookie
from rest_framework import viewsets, status
from rest_framework.decorators import action, api_view
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from .models import Material, IssueOrder, OrderEvent
from .serializers import MaterialSerializer, IssueOrderSerializer, EventSerializer, TransitionSerializer
from .services import transition, record_event


@login_required
@ensure_csrf_cookie
def dashboard(request):
    return render(request, "warehouse/dashboard.html")


class MaterialViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Material.objects.all()
    serializer_class = MaterialSerializer

    def get_queryset(self):
        qs = super().get_queryset()
        cat = self.request.query_params.get("category")
        if cat:
            if cat not in Material.Category.values:
                raise ValidationError({"category": "Неизвестная категория."})
            qs = qs.filter(category=cat)
        return qs


class IssueOrderViewSet(viewsets.ModelViewSet):
    serializer_class = IssueOrderSerializer

    def get_queryset(self):
        qs = IssueOrder.objects.filter(owner=self.request.user).select_related("material", "owner")
        if self.action == "list":
            state = self.request.query_params.get("status")
            cat = self.request.query_params.get("category")
            if state:
                if state not in IssueOrder.Status.values:
                    raise ValidationError({"status": "Неизвестный статус."})
                qs = qs.filter(status=state)
            if cat:
                if cat not in Material.Category.values:
                    raise ValidationError({"category": "Неизвестная категория."})
                qs = qs.filter(material__category=cat)
        return qs

    @transaction.atomic
    def perform_create(self, serializer):
        order = serializer.save(owner=self.request.user)
        record_event(order, self.request.user, OrderEvent.Kind.CREATED, "Заявка создана как черновик.")

    @transaction.atomic
    def update(self, request, *args, **kwargs):
        partial = kwargs.pop("partial", False)
        obj = get_object_or_404(self.get_queryset().select_for_update(), pk=kwargs["pk"])
        self.check_object_permissions(request, obj)
        serializer = self.get_serializer(obj, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)
        changed = any(getattr(obj, name) != value for name, value in serializer.validated_data.items())
        if changed:
            order = serializer.save()
            record_event(order, request.user, OrderEvent.Kind.UPDATED, "Изменены данные черновика.")
        return Response(serializer.data)

    @transaction.atomic
    def destroy(self, request, *args, **kwargs):
        obj = get_object_or_404(self.get_queryset().select_for_update(), pk=kwargs["pk"])
        self.check_object_permissions(request, obj)
        if obj.status not in [IssueOrder.Status.DRAFT, IssueOrder.Status.CANCELLED]:
            raise ValidationError({"detail": "Удалять можно только черновик или отменённую заявку."})
        record_event(obj, request.user, OrderEvent.Kind.DELETED, "Заявка удалена.")
        obj.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=True, methods=["post"], url_path="transition")
    def change_state(self, request, pk=None):
        obj = self.get_object()
        data = TransitionSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        try:
            order = transition(obj.pk, request.user, data.validated_data["action"])
        except IssueOrder.DoesNotExist:
            from rest_framework.exceptions import NotFound
            raise NotFound()
        return Response(self.get_serializer(order).data)

    @action(detail=True, methods=["get"])
    def history(self, request, pk=None):
        obj = self.get_object()
        events = obj.events.select_related("actor")
        return Response(EventSerializer(events, many=True).data)


@api_view(["GET"])
def categories(request):
    # Enumerate categories actually present in the database, not a JS array.
    codes = Material.objects.order_by("category").values_list("category", flat=True).distinct()
    labels = dict(Material.Category.choices)
    return Response([{"code": code, "name": labels[code]} for code in codes])
