"""One Item master for stock and purchases.

Stock items get category, HSN, GST %, sale rate and "Keep stock". Every "item you buy" (PurchaseItem)
becomes an item (same name -> the existing item, else a new one with "Keep stock" off), purchase bills
point to it, and the old PurchaseItem list is removed.
"""
import re
from decimal import Decimal

import django.db.models.deletion
from django.db import migrations, models


def _code(name, taken):
    words = re.findall(r'[A-Za-z0-9]+', name) or ['ITEM']
    base = '-'.join(w[:3] for w in words[:2]).upper()
    code, n = base, 2
    while code in taken:
        code, n = f'{base}-{n}', n + 1
    return code


def purchase_items_to_items(apps, schema_editor):
    StockItem = apps.get_model('erp', 'StockItem')
    PurchaseItem = apps.get_model('erp', 'PurchaseItem')
    Purchase = apps.get_model('erp', 'Purchase')
    taken = set(StockItem.objects.values_list('code', flat=True))
    for p_item in PurchaseItem.objects.order_by('order', 'id'):
        item = StockItem.objects.filter(description__iexact=p_item.name).first()
        if item is None:
            bills = Purchase.objects.filter(old_item=p_item).order_by('-date', '-id')
            last = bills.first()
            code = _code(p_item.name, taken)
            taken.add(code)
            item = StockItem.objects.create(
                code=code, description=p_item.name, unit=(last.unit if last and last.unit else 'pcs'),
                rate=(last.rate if last else Decimal('0')),
                gst_percent=(last.gst_percent if last else Decimal('18')),
                keep_stock=False, order=100 + p_item.order, is_active=p_item.is_active)
        Purchase.objects.filter(old_item=p_item).update(item=item)


class Migration(migrations.Migration):

    dependencies = [
        ('erp', '0010_department'),
    ]

    operations = [
        migrations.CreateModel(
            name='ItemCategory',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('name', models.CharField(max_length=80, unique=True)),
                ('order', models.PositiveSmallIntegerField(default=0)),
                ('is_active', models.BooleanField(default=True, verbose_name='In use')),
            ],
            options={'ordering': ['order', 'id'], 'abstract': False, 'verbose_name_plural': 'item categories'},
        ),
        migrations.AlterModelOptions(name='stockitem', options={'ordering': ['order', 'id'], 'verbose_name': 'item'}),
        migrations.AlterField(model_name='stockitem', name='code',
                              field=models.CharField(max_length=20, unique=True, verbose_name='Item code')),
        migrations.AlterField(model_name='stockitem', name='description',
                              field=models.CharField(max_length=150, verbose_name='Item name')),
        migrations.AlterField(model_name='stockitem', name='rate', field=models.DecimalField(
            decimal_places=2, default=Decimal('0'), help_text='Your list rate per unit. Stock values use this rate.',
            max_digits=12, verbose_name='Purchase rate ₹')),
        migrations.AddField(model_name='stockitem', name='category', field=models.ForeignKey(
            blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='items',
            to='erp.itemcategory')),
        migrations.AddField(model_name='stockitem', name='hsn_code', field=models.CharField(
            blank=True, max_length=20, verbose_name='HSN / SAC code')),
        migrations.AddField(model_name='stockitem', name='gst_percent', field=models.DecimalField(
            decimal_places=2, default=Decimal('18'), max_digits=5, verbose_name='GST %')),
        migrations.AddField(model_name='stockitem', name='sale_rate', field=models.DecimalField(
            decimal_places=2, default=Decimal('0'), help_text='If you also sell this item as it is', max_digits=12,
            verbose_name='Sale rate ₹')),
        migrations.AddField(model_name='stockitem', name='keep_stock', field=models.BooleanField(
            default=True, help_text='Untick for services like binding job work', verbose_name='Keep stock')),

        # Purchase bills: PurchaseItem -> StockItem
        migrations.RenameField(model_name='purchase', old_name='item', new_name='old_item'),
        migrations.AlterField(model_name='purchase', name='old_item', field=models.ForeignKey(
            on_delete=django.db.models.deletion.PROTECT, related_name='+', to='erp.purchaseitem')),
        migrations.AddField(model_name='purchase', name='item', field=models.ForeignKey(
            null=True, on_delete=django.db.models.deletion.PROTECT, related_name='purchases', to='erp.stockitem')),
        migrations.RunPython(purchase_items_to_items, migrations.RunPython.noop),
        migrations.RemoveField(model_name='purchase', name='old_item'),
        migrations.AlterField(model_name='purchase', name='item', field=models.ForeignKey(
            on_delete=django.db.models.deletion.PROTECT, related_name='purchases', to='erp.stockitem')),
        migrations.DeleteModel(name='PurchaseItem'),
    ]
