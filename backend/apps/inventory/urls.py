from rest_framework.routers import SimpleRouter

from . import views

router = SimpleRouter()
router.register("suppliers", views.SupplierViewSet, basename="supplier")
router.register("items", views.InventoryItemViewSet, basename="inventory-item")
router.register("receipts", views.PurchaseReceiptViewSet, basename="purchase-receipt")

urlpatterns = router.urls
