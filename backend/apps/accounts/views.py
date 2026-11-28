from rest_framework.decorators import api_view
from rest_framework.response import Response

from .serializers import UserSerializer


@api_view(["GET"])
def me(request):
    """Datos del usuario autenticado y sus roles. El login JWT llega con T14."""
    return Response(UserSerializer(request.user).data)
