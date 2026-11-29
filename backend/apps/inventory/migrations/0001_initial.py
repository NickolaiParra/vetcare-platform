# Generated for T11: modelos de inventario

import django.db.models.deletion
import django.utils.timezone
import uuid
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="Supplier",
            fields=[
                ("id", models.AutoField(db_column="supplier_id", primary_key=True, serialize=False)),
                ("name", models.CharField(max_length=150)),
                ("contact_name", models.CharField(blank=True, max_length=100)),
                ("email", models.EmailField(blank=True, max_length=255)),
                ("phone", models.CharField(blank=True, max_length=20)),
                ("address", models.CharField(blank=True, max_length=255)),
            ],
            options={
                "verbose_name": "proveedor",
                "verbose_name_plural": "proveedores",
                "db_table": "supplier",
                "ordering": ["name"],
            },
        ),
        migrations.CreateModel(
            name="InventoryItem",
            fields=[
                (
                    "id",
                    models.UUIDField(
                        db_column="inventory_item_id",
                        default=uuid.uuid4,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                ("name", models.CharField(max_length=150)),
                (
                    "item_type",
                    models.CharField(
                        choices=[
                            ("MEDICINE", "Medicamento"),
                            ("VACCINE", "Vacuna"),
                            ("SUPPLY", "Insumo"),
                        ],
                        max_length=10,
                    ),
                ),
                ("sku", models.CharField(blank=True, max_length=50)),
                ("minimum_threshold", models.PositiveIntegerField(default=0)),
                ("is_active", models.BooleanField(default=True)),
                (
                    "supplier",
                    models.ForeignKey(
                        db_column="supplier_id",
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="inventory_items",
                        to="inventory.supplier",
                    ),
                ),
            ],
            options={
                "verbose_name": "ítem de inventario",
                "verbose_name_plural": "ítems de inventario",
                "db_table": "inventory_item",
                "ordering": ["name"],
            },
        ),
        migrations.CreateModel(
            name="PurchaseReceipt",
            fields=[
                (
                    "id",
                    models.UUIDField(
                        db_column="purchase_receipt_id",
                        default=uuid.uuid4,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                ("receipt_number", models.CharField(max_length=100)),
                ("received_at", models.DateTimeField(default=django.utils.timezone.now)),
                ("notes", models.TextField(blank=True)),
                (
                    "received_by",
                    models.ForeignKey(
                        db_column="received_by_user_id",
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="purchase_receipts",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    "supplier",
                    models.ForeignKey(
                        db_column="supplier_id",
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="purchase_receipts",
                        to="inventory.supplier",
                    ),
                ),
            ],
            options={
                "verbose_name": "recepción de compra",
                "verbose_name_plural": "recepciones de compra",
                "db_table": "purchase_receipt",
                "ordering": ["-received_at"],
            },
        ),
        migrations.CreateModel(
            name="InventoryBatch",
            fields=[
                (
                    "id",
                    models.UUIDField(
                        db_column="inventory_batch_id",
                        default=uuid.uuid4,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                ("lot_number", models.CharField(max_length=100)),
                ("expiration_date", models.DateField()),
                ("quantity_received", models.PositiveIntegerField()),
                ("quantity_remaining", models.PositiveIntegerField()),
                (
                    "item",
                    models.ForeignKey(
                        db_column="inventory_item_id",
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="batches",
                        to="inventory.inventoryitem",
                    ),
                ),
                (
                    "purchase_receipt",
                    models.ForeignKey(
                        db_column="purchase_receipt_id",
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="batches",
                        to="inventory.purchasereceipt",
                    ),
                ),
            ],
            options={
                "verbose_name": "lote de inventario",
                "verbose_name_plural": "lotes de inventario",
                "db_table": "inventory_batch",
                "ordering": ["expiration_date", "lot_number"],
            },
        ),
        migrations.CreateModel(
            name="StockConsumption",
            fields=[
                (
                    "id",
                    models.UUIDField(
                        db_column="stock_consumption_id",
                        default=uuid.uuid4,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                ("quantity", models.PositiveIntegerField()),
                (
                    "origin",
                    models.CharField(
                        choices=[
                            ("PRESCRIPTION", "Prescripción"),
                            ("VACCINATION", "Vacunación"),
                            ("SUPPLY", "Consumo de insumos"),
                            ("ADJUSTMENT", "Ajuste"),
                        ],
                        max_length=20,
                    ),
                ),
                ("consumed_at", models.DateTimeField(default=django.utils.timezone.now)),
                ("reference", models.CharField(blank=True, max_length=100)),
                (
                    "batch",
                    models.ForeignKey(
                        db_column="inventory_batch_id",
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="consumptions",
                        to="inventory.inventorybatch",
                    ),
                ),
                (
                    "consumed_by",
                    models.ForeignKey(
                        db_column="consumed_by_user_id",
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="stock_consumptions",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    "item",
                    models.ForeignKey(
                        db_column="inventory_item_id",
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="consumptions",
                        to="inventory.inventoryitem",
                    ),
                ),
            ],
            options={
                "verbose_name": "consumo de stock",
                "verbose_name_plural": "consumos de stock",
                "db_table": "stock_consumption",
                "ordering": ["-consumed_at"],
            },
        ),
        migrations.CreateModel(
            name="StockAlert",
            fields=[
                (
                    "id",
                    models.UUIDField(
                        db_column="stock_alert_id",
                        default=uuid.uuid4,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                (
                    "alert_type",
                    models.CharField(
                        choices=[
                            ("LOW_STOCK", "Stock bajo"),
                            ("EXPIRATION", "Próximo a vencer"),
                        ],
                        max_length=15,
                    ),
                ),
                ("generated_at", models.DateTimeField(default=django.utils.timezone.now)),
                ("resolved_at", models.DateTimeField(blank=True, null=True)),
                (
                    "item",
                    models.ForeignKey(
                        db_column="inventory_item_id",
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="alerts",
                        to="inventory.inventoryitem",
                    ),
                ),
            ],
            options={
                "verbose_name": "alerta de stock",
                "verbose_name_plural": "alertas de stock",
                "db_table": "stock_alert",
                "ordering": ["-generated_at"],
            },
        ),
        migrations.AddConstraint(
            model_name="inventoryitem",
            constraint=models.UniqueConstraint(
                fields=("name", "item_type"), name="unique_inventory_item"
            ),
        ),
        migrations.AddConstraint(
            model_name="purchasereceipt",
            constraint=models.UniqueConstraint(
                fields=("supplier", "receipt_number"), name="unique_supplier_receipt"
            ),
        ),
        migrations.AddConstraint(
            model_name="inventorybatch",
            constraint=models.UniqueConstraint(
                fields=("item", "lot_number"), name="unique_item_lot"
            ),
        ),
        migrations.AddConstraint(
            model_name="inventorybatch",
            constraint=models.CheckConstraint(
                condition=models.Q(("quantity_remaining__lte", models.F("quantity_received"))),
                name="remaining_not_over_received",
            ),
        ),
        migrations.AddConstraint(
            model_name="stockconsumption",
            constraint=models.CheckConstraint(
                condition=models.Q(("quantity__gt", 0)),
                name="consumption_quantity_positive",
            ),
        ),
    ]
