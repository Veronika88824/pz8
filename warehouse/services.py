from django.db import transaction
from django.db.models import F
from django.utils import timezone
from rest_framework.exceptions import ValidationError
from .models import IssueOrder, Material, OrderEvent

Status = IssueOrder.Status
Kind = OrderEvent.Kind

TRANSITIONS = {
    Status.DRAFT: {"reserve": Status.RESERVED, "cancel": Status.CANCELLED},
    Status.RESERVED: {"issue": Status.ISSUED, "cancel": Status.CANCELLED},
    Status.ISSUED: {},
    Status.CANCELLED: {},
}


def record_event(order, actor, kind, details):
    return OrderEvent.objects.create(
        order=order, order_number=order.pk, actor=actor, kind=kind, details=details
    )


@transaction.atomic
def transition(order_id, actor, action):
    # Повторно проверяем владельца и состояние внутри транзакции.
    order = IssueOrder.objects.select_for_update().get(pk=order_id, owner=actor)
    target = TRANSITIONS[order.status].get(action)
    if target is None:
        raise ValidationError({"detail": "Недопустимый переход из текущего состояния."})

    old_label = order.get_status_display()
    if action == "reserve":
        # Условное обновление на уровне БД: остаток не станет отрицательным.
        updated = Material.objects.filter(pk=order.material_id, available__gte=order.quantity).update(
            available=F("available") - order.quantity
        )
        if updated != 1:
            raise ValidationError({"detail": "Недостаточно свободного остатка на складе."})
        detail = f"Со склада зарезервировано {order.quantity} ед."
        kind = Kind.RESERVED
    elif action == "issue":
        # Остаток уже уменьшен при резервировании; повторно не списываем.
        detail = f"Выдано {order.quantity} ед. из резерва."
        kind = Kind.ISSUED
    else:
        if order.status == Status.RESERVED:
            Material.objects.filter(pk=order.material_id).update(available=F("available") + order.quantity)
            detail = f"Резерв снят: {order.quantity} ед. возвращено в свободный остаток."
        else:
            detail = "Черновик отменён, складской остаток не изменён."
        kind = Kind.CANCELLED

    old_status = order.status
    # CAS дополнительно защищает от повторного конкурентного перехода.
    updated = IssueOrder.objects.filter(pk=order.pk, owner=actor, status=old_status).update(
        status=target, updated_at=timezone.now()
    )
    if updated != 1:
        raise ValidationError({"detail": "Состояние уже изменилось. Обновите список."})
    order.refresh_from_db()
    record_event(order, actor, kind, f"{old_label} → {order.get_status_display()}. {detail}")
    return order
