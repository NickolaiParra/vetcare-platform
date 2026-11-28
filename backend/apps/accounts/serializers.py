from rest_framework import serializers

from .models import User


class UserSerializer(serializers.ModelSerializer):
    roles = serializers.SlugRelatedField(many=True, read_only=True, slug_field="role_name")

    class Meta:
        model = User
        fields = ["id", "email", "first_name", "last_name", "phone", "is_active", "roles"]
        read_only_fields = fields
