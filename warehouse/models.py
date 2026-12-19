from django.conf import settings
from django.db import models
from django.db.models import Q


class Material(models.Model):
    class Category(models.TextChoices):
        OFFICE = "office", "Канцелярия"
        LAB = "lab", "Лаборатория"
        PACK = "pack", "Упаковка"

    name = models.CharField("Наименование", max_length=120, unique=True)
    sku = models.CharField("Артикул", max_length=30, unique=True)
    category = models.CharField("Категория", max_length=20, choices=Category.choices)
    available = models.PositiveIntegerField("Свободный остаток")

    class Meta:
        ordering = ["name"]
        constraints = [models.CheckConstraint(condition=Q(available__gte=0), name="material_nonnegative")]

    def __str__(self):
        return self.name


class IssueOrder(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Черновик"
        RESERVED = "reserved", "Зарезервировано"
        ISSUED = "issued", "Выдано"
        CANCELLED = "cancelled", "Отменено"

    material = models.ForeignKey(Material, on_delete=models.PROTECT, related_name="orders")
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="issue_orders")
    quantity = models.PositiveIntegerField()
    purpose = models.CharField(max_length=250)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.DRAFT)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        constraints = [
            models.CheckConstraint(condition=Q(quantity__gt=0), name="order_positive_quantity"),
            models.CheckConstraint(condition=Q(status__in=["draft", "reserved", "issued", "cancelled"]),
                                   name="order_valid_status"),
        ]
        indexes = [models.Index(fields=["owner", "status"])]

    def __str__(self):
        return f"Заявка №{self.pk}"


class OrderEvent(models.Model):
    class Kind(models.TextChoices):
        CREATED = "created", "Создание"
        UPDATED = "updated", "Редактирование"
        RESERVED = "reserved", "Резервирование"
        ISSUED = "issued", "Выдача"
        CANCELLED = "cancelled", "Отмена"
        DELETED = "deleted", "Удаление"

    # SET_NULL сохраняет историю физически удалённой заявки.
    order = models.ForeignKey(IssueOrder, null=True, on_delete=models.SET_NULL, related_name="events")
    order_number = models.PositiveIntegerField()
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    kind = models.CharField(max_length=12, choices=Kind.choices)
    details = models.CharField(max_length=300)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
