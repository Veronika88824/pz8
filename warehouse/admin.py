from django.contrib import admin
from .models import Material, IssueOrder, OrderEvent

@admin.register(Material)
class MaterialAdmin(admin.ModelAdmin):
    list_display = ["sku", "name", "category", "available"]
    list_filter = ["category"]
    search_fields = ["name", "sku"]

@admin.register(IssueOrder)
class IssueOrderAdmin(admin.ModelAdmin):
    list_display = ["id", "material", "quantity", "status", "owner", "created_at"]
    list_filter = ["status", "material__category"]
    readonly_fields = [f.name for f in IssueOrder._meta.fields]
    def has_add_permission(self, request): return False
    def has_delete_permission(self, request, obj=None): return False

@admin.register(OrderEvent)
class OrderEventAdmin(admin.ModelAdmin):
    list_display = ["order_number", "kind", "actor", "created_at"]
    list_filter = ["kind"]
    readonly_fields = [f.name for f in OrderEvent._meta.fields]
    def has_add_permission(self, request): return False
    def has_delete_permission(self, request, obj=None): return False
