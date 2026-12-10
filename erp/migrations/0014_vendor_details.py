"""Vendor master: Supplier gets code, type, contact, address, tax, bank and terms."""

import django.db.models.deletion
from decimal import Decimal
from django.db import migrations, models


def give_codes(apps, schema_editor):
    """Existing suppliers get V-0001, V-0002 ... in list order."""
    Supplier = apps.get_model('erp', 'Supplier')
    for n, vendor in enumerate(Supplier.objects.order_by('order', 'id'), start=1):
        vendor.code = f'V-{n:04d}'
        vendor.save(update_fields=['code'])


class Migration(migrations.Migration):

    dependencies = [
        ('erp', '0013_rights_pages'),
    ]

    operations = [
        migrations.AlterModelOptions(
            name='supplier',
            options={'ordering': ['order', 'id'], 'verbose_name': 'vendor'},
        ),
        migrations.AddField(
            model_name='supplier',
            name='account_name',
            field=models.CharField(blank=True, max_length=120, verbose_name='Account name'),
        ),
        migrations.AddField(
            model_name='supplier',
            name='account_no',
            field=models.CharField(blank=True, max_length=30, verbose_name='Account number'),
        ),
        migrations.AddField(
            model_name='supplier',
            name='address',
            field=models.TextField(blank=True),
        ),
        migrations.AddField(
            model_name='supplier',
            name='alt_phone',
            field=models.CharField(blank=True, max_length=30, verbose_name='Other phone'),
        ),
        migrations.AddField(
            model_name='supplier',
            name='bank_name',
            field=models.CharField(blank=True, max_length=80, verbose_name='Bank name'),
        ),
        migrations.AddField(
            model_name='supplier',
            name='category',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='vendors', to='erp.itemcategory', verbose_name='Main supply'),
        ),
        migrations.AddField(
            model_name='supplier',
            name='code',
            field=models.CharField(blank=True, help_text='Leave blank to get the next number (V-0001 ...)', max_length=20, verbose_name='Vendor code'),
        ),
        migrations.AddField(
            model_name='supplier',
            name='contact_person',
            field=models.CharField(blank=True, max_length=80, verbose_name='Contact person'),
        ),
        migrations.AddField(
            model_name='supplier',
            name='country',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='vendors', to='erp.country'),
        ),
        migrations.AddField(
            model_name='supplier',
            name='credit_limit',
            field=models.DecimalField(decimal_places=2, default=Decimal('0'), help_text='Most you want to owe them at a time (0 = no limit)', max_digits=12, verbose_name='Credit limit ₹'),
        ),
        migrations.AddField(
            model_name='supplier',
            name='district',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='vendors', to='erp.district'),
        ),
        migrations.AddField(
            model_name='supplier',
            name='email',
            field=models.EmailField(blank=True, max_length=254),
        ),
        migrations.AddField(
            model_name='supplier',
            name='gstin',
            field=models.CharField(blank=True, max_length=15, verbose_name='GSTIN'),
        ),
        migrations.AddField(
            model_name='supplier',
            name='ifsc',
            field=models.CharField(blank=True, max_length=11, verbose_name='IFSC'),
        ),
        migrations.AddField(
            model_name='supplier',
            name='note',
            field=models.TextField(blank=True, verbose_name='Notes'),
        ),
        migrations.AddField(
            model_name='supplier',
            name='pan',
            field=models.CharField(blank=True, max_length=10, verbose_name='PAN'),
        ),
        migrations.AddField(
            model_name='supplier',
            name='pincode',
            field=models.CharField(blank=True, max_length=10, verbose_name='PIN code'),
        ),
        migrations.AddField(
            model_name='supplier',
            name='state',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='vendors', to='erp.state'),
        ),
        migrations.AddField(
            model_name='supplier',
            name='upi_id',
            field=models.CharField(blank=True, max_length=80, verbose_name='UPI ID'),
        ),
        migrations.AddField(
            model_name='supplier',
            name='vendor_type',
            field=models.CharField(choices=[('material', 'Material supplier'), ('job_work', 'Job work'), ('service', 'Service')], default='material', max_length=10, verbose_name='Vendor type'),
        ),
        migrations.RunPython(give_codes, migrations.RunPython.noop),
        migrations.AlterField(
            model_name='supplier',
            name='code',
            field=models.CharField(blank=True, help_text='Leave blank to get the next number (V-0001 ...)', max_length=20, unique=True, verbose_name='Vendor code'),
        ),
    ]
