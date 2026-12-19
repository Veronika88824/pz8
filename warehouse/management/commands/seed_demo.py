from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
import os
from django.db import transaction
from warehouse.models import Material, IssueOrder, OrderEvent
from warehouse.services import record_event, transition

class Command(BaseCommand):
    help = "Создать демонстрационные данные без перезаписи существующих записей."

    @transaction.atomic
    def handle(self, *args, **options):
        User = get_user_model()
        # Only a newly created account receives a password; never reset existing accounts.
        def ensure_user(username, variable):
            user = User.objects.filter(username=username).first()
            if user and user.has_usable_password() and user.password:
                return user
            password = os.environ.get(variable)
            if not password or len(password) < 12:
                raise CommandError("Set " + variable + " to a password of at least 12 characters")
            if user is None:
                user = User(username=username)
            user.set_password(password)
            user.save()
            return user

        demo = ensure_user("student", "PZ8_STUDENT_PASSWORD")
        reviewer = ensure_user("reviewer", "PZ8_REVIEWER_PASSWORD")

        for sku, name, category, available in [
            ("OFF-001", "Бумага А4", "office", 60),
            ("OFF-002", "Маркер перманентный", "office", 24),
            ("LAB-001", "Перчатки нитриловые", "lab", 45),
            ("LAB-002", "Пробирки пластиковые", "lab", 18),
            ("PKG-001", "Коробка картонная", "pack", 32),
        ]:
            Material.objects.get_or_create(sku=sku, defaults=dict(name=name, category=category, available=available))

        # Seed используется только при первом запуске базы.
        if not IssueOrder.objects.exists() and not OrderEvent.objects.exists():
            for owner, sku, quantity, purpose, actions in [
                (demo, "OFF-001", 8, "Печать учебных материалов", ["reserve"]),
                (demo, "LAB-001", 10, "Подготовка лаборатории", []),
                (demo, "PKG-001", 4, "Упаковка комплекта", ["reserve", "issue"]),
                (reviewer, "LAB-002", 3, "Демонстрация чужой заявки", []),
            ]:
                order = IssueOrder.objects.create(owner=owner, material=Material.objects.get(sku=sku),
                                                  quantity=quantity, purpose=purpose)
                record_event(order, owner, OrderEvent.Kind.CREATED, "Заявка создана как черновик.")
                for action in actions:
                    transition(order.pk, owner, action)
        self.stdout.write(self.style.SUCCESS("Демонстрационные данные готовы."))
