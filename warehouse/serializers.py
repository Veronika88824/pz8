from rest_framework import serializers
from .models import Material, IssueOrder, OrderEvent


class MaterialSerializer(serializers.ModelSerializer):
    category_label = serializers.CharField(source="get_category_display", read_only=True)

    class Meta:
        model = Material
        fields = ["id", "name", "sku", "category", "category_label", "available"]


class IssueOrderSerializer(serializers.ModelSerializer):
    owner = serializers.CharField(source="owner.username", read_only=True)
    material_name = serializers.CharField(source="material.name", read_only=True)
    category = serializers.CharField(source="material.category", read_only=True)
    category_label = serializers.CharField(source="material.get_category_display", read_only=True)
    available = serializers.IntegerField(source="material.available", read_only=True)
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    quantity = serializers.IntegerField(min_value=1, max_value=1000000)
    purpose = serializers.CharField(max_length=250, allow_blank=False, trim_whitespace=True)

    class Meta:
        model = IssueOrder
        fields = ["id", "material", "material_name", "category", "category_label", "available",
                  "owner", "quantity", "purpose", "status", "status_label", "created_at", "updated_at"]
        read_only_fields = ["id", "status", "created_at", "updated_at"]

    def validate(self, attrs):
        prohibited = set(self.initial_data) - {"material", "quantity", "purpose"}
        if prohibited:
            raise serializers.ValidationError({"detail": "Нельзя менять служебные поля напрямую: " +
                                                ", ".join(sorted(prohibited)) + "."})
        if self.instance and self.instance.status != IssueOrder.Status.DRAFT:
            raise serializers.ValidationError({"detail": "Редактировать можно только черновик."})
        return attrs


class EventSerializer(serializers.ModelSerializer):
    actor = serializers.CharField(source="actor.username", read_only=True)
    kind_label = serializers.CharField(source="get_kind_display", read_only=True)

    class Meta:
        model = OrderEvent
        fields = ["id", "order_number", "actor", "kind", "kind_label", "details", "created_at"]


class TransitionSerializer(serializers.Serializer):
    action = serializers.ChoiceField(choices=["reserve", "issue", "cancel"])
