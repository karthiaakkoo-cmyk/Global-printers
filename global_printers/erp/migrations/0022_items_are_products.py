"""Items = what you make and sell (Product, Item groups). Everything you buy and use up (paper, ink,
plates, chemicals, blankets, gum ...) stays in StockItem, now called Consumables, so the old
"Consumables" page (one section only) goes and that section is renamed "Other consumables"."""

import django.db.models.deletion
from decimal import Decimal
from django.db import migrations, models

# Item groups, from the daily work sheets (cover production, multicolour, single colour, binding)
ITEM_GROUPS = ['Covers and envelopes', 'Bill books and pads', 'Letter heads and stationery',
               'Notices and pamphlets', 'Invitations and cards', 'Calendars', 'Labels and stickers',
               'Books, files and records', 'Certificates', 'Boxes and cartons']


def rename_section_and_seed_groups(apps, schema_editor):
    Section = apps.get_model('erp', 'ItemSection')
    if not Section.objects.filter(name__iexact='Other consumables').exists():
        Section.objects.filter(name__iexact='Consumables').update(name='Other consumables')
    Group = apps.get_model('erp', 'ProductGroup')
    for i, name in enumerate(ITEM_GROUPS, start=1):
        Group.objects.get_or_create(name=name, defaults={'order': i})


def back(apps, schema_editor):
    Section = apps.get_model('erp', 'ItemSection')
    if not Section.objects.filter(name__iexact='Consumables').exists():
        Section.objects.filter(name__iexact='Other consumables').update(name='Consumables')


class Migration(migrations.Migration):

    dependencies = [
        ('erp', '0021_consumables'),
    ]

    operations = [
        migrations.CreateModel(
            name='Product',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('code', models.CharField(blank=True, editable=False, help_text='Given automatically: IT-0001, IT-0002 ...', max_length=20, unique=True, verbose_name='Item code')),
                ('name', models.CharField(max_length=150, unique=True, verbose_name='Item name')),
                ('size', models.CharField(blank=True, max_length=40)),
                ('gsm', models.PositiveSmallIntegerField(blank=True, null=True, verbose_name='GSM')),
                ('colours', models.CharField(choices=[('single', 'Single colour'), ('two', 'Two colour'), ('multi', 'Multicolour'), ('none', 'Plain (no print)')], default='single', max_length=10, verbose_name='Printing')),
                ('sides', models.CharField(choices=[('single', 'Single side'), ('fb', 'Front and back (F/B)')], default='single', max_length=10, verbose_name='Sides')),
                ('finishing', models.CharField(blank=True, help_text='Water coat, lamination, die cut, numbering ...', max_length=120, verbose_name='Finishing')),
                ('unit', models.CharField(default='pcs', max_length=20, verbose_name='Sold per')),
                ('pack_qty', models.PositiveIntegerField(blank=True, help_text='e.g. 250 covers in a box', null=True, verbose_name='Pieces per box / bundle')),
                ('hsn_code', models.CharField(blank=True, max_length=20, verbose_name='HSN / SAC code')),
                ('gst_percent', models.DecimalField(decimal_places=2, default=Decimal('18'), max_digits=5, verbose_name='GST %')),
                ('sale_rate', models.DecimalField(decimal_places=2, default=Decimal('0'), help_text='Your rate per unit', max_digits=12, verbose_name='Sale rate ₹')),
                ('note', models.TextField(blank=True, verbose_name='Notes')),
                ('order', models.PositiveSmallIntegerField(default=0)),
                ('is_active', models.BooleanField(default=True, verbose_name='In use')),
                ('machine', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='products', to='erp.machine', verbose_name='Usually made on')),
            ],
            options={
                'verbose_name': 'item',
                'ordering': ['order', 'id'],
            },
        ),
        migrations.CreateModel(
            name='ProductGroup',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('name', models.CharField(max_length=80, unique=True)),
                ('order', models.PositiveSmallIntegerField(default=0)),
                ('is_active', models.BooleanField(default=True, verbose_name='In use')),
            ],
            options={
                'verbose_name': 'item group',
                'ordering': ['order', 'id'],
                'abstract': False,
            },
        ),
        migrations.DeleteModel(
            name='Consumable',
        ),
        migrations.AlterModelOptions(
            name='stockitem',
            options={'ordering': ['order', 'id'], 'verbose_name': 'consumable'},
        ),
        migrations.AddField(
            model_name='product',
            name='paper',
            field=models.ForeignKey(blank=True, help_text='The consumable it is printed on', null=True, on_delete=django.db.models.deletion.PROTECT, related_name='products', to='erp.stockitem', verbose_name='Paper / board'),
        ),
        migrations.AddField(
            model_name='product',
            name='group',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='items', to='erp.productgroup', verbose_name='Item group'),
        ),
        migrations.RunPython(rename_section_and_seed_groups, back),
    ]
