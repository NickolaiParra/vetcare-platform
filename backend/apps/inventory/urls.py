from django.urls import path
from rest_framework.routers import SimpleRouter

from . import views

router = SimpleRouter()
router.register("suppliers", views.SupplierViewSet, basename="supplier")
router.register("items", views.InventoryItemViewSet, basename="inventory-item")
router.register("batches", views.InventoryBatchViewSet, basename="inventory-batch")
router.register("receipts", views.PurchaseReceiptViewSet, basename="purchase-receipt")

urlpatterns = [
    path("dashboard/", views.InventoryDashboardView.as_view(), name="inventory-dashboard"),
    path("stock/", views.StockItemsView.as_view(), name="inventory-stock"),
    path("consumptions/", views.ManualConsumptionView.as_view(), name="inventory-consumptions"),
    *router.urls,
]
