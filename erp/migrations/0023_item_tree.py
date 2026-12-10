"""Items get the same tree as consumables: Section -> Category -> Sub-category.
The item groups become the sections; categories and sub-categories are added (from the daily work sheets),
and existing items are placed by their name (Kraft cover ..., White cover ..., Vibuthi cover ...)."""

import django.db.models.deletion
from django.db import migrations, models

# section -> [(category, [sub-categories])]
ITEM_TREE = {
    'Covers and envelopes': [
        ('Kraft cover', ['Plain', 'Printed']), ('White cover', ['Plain', 'Printed']),
        ('Window cover', ['Plain', 'Printed']), ('Manila cover', ['Plain', 'Printed']),
        ('Buff cover', ['Plain', 'Printed']), ('Vibuthi cover', ['Printed']), ('Pen cover', ['Plain', 'Printed']),
        ('X-ray cover', ['Big', 'Small']),
    ],
    'Bill books and pads': [
        ('Bill book', ['Single copy', 'Duplicate', 'Triplicate']), ('Receipt book', ['Single copy', 'Duplicate']),
        ('Pad', ['Letter pad', 'Prescription pad', 'Order pad', 'Court pad']), ('Token and coupon', ['Meals token', 'Coupon']),
    ],
    'Letter heads and stationery': [
        ('Letter head', ['Single colour', 'Multicolour']), ('Visiting card', ['Single side', 'Both sides']),
        ('Envelope print', ['9 x 4', '10.5 x 4.5']),
    ],
    'Notices and pamphlets': [
        ('Notice', ['Kovil notice', 'Shop notice', 'Hospital notice', 'School notice']),
        ('Brochure', []), ('Wrapper', []),
    ],
    'Invitations and cards': [('Wedding invitation', []), ('Function invitation', []), ('Greeting card', [])],
    'Calendars': [('Wall calendar', ['Single sheet', 'Monthly']), ('Daily calendar', [])],
    'Labels and stickers': [('Sticker', []), ('Label', [])],
    'Books, files and records': [
        ('Record note book', []), ('File', ['File board', 'Kraft file']), ('Ledger', []), ('Exam paper', []),
    ],
    'Certificates': [('Certificate', [])],
    'Boxes and cartons': [('Box', ['Grey board', 'Duplex'])],
}


def seed_and_place(apps, schema_editor):
    Section = apps.get_model('erp', 'ProductSection')
    Category = apps.get_model('erp', 'ProductCategory')
    Sub = apps.get_model('erp', 'ProductSubCategory')
    Product = apps.get_model('erp', 'Product')
    order = 0
    for s_i, (s_name, cats) in enumerate(ITEM_TREE.items(), start=1):
        section, _ = Section.objects.get_or_create(name=s_name, defaults={'order': s_i})
        for c_name, subs in cats:
            order += 1
            category, created = Category.objects.get_or_create(name=c_name, defaults={'section': section, 'order': order})
            if not created and category.section_id is None:
                category.section = section
                category.save(update_fields=['section'])
            for i, sub_name in enumerate(subs, start=1):
                Sub.objects.get_or_create(category=category, name=sub_name, defaults={'order': i})
    # existing items: category from the start of the name, sub-category Plain / Printed / Big / Small
    for item in Product.objects.filter(category__isnull=True):
        low = item.name.lower()
        category = next((c for c in Category.objects.all() if low.startswith(c.name.lower())), None)
        if category is None and low.startswith('kraft pen cover'):
            category = Category.objects.filter(name='Pen cover').first()
        if category is None:
            continue
        if 'big' in low or 'small' in low:
            sub_name = 'Big' if 'big' in low else 'Small'
        else:
            sub_name = 'Plain' if item.colours == 'none' else 'Printed'
        item.category = category
        item.section_id = item.section_id or category.section_id
        item.sub_category = Sub.objects.filter(category=category, name=sub_name).first()
        item.save(update_fields=['category', 'section', 'sub_category'])


class Migration(migrations.Migration):

    dependencies = [
        ('erp', '0022_items_are_products'),
    ]

    operations = [
        migrations.RenameModel('ProductGroup', 'ProductSection'),
        migrations.AlterModelOptions(name='productsection',
                                     options={'ordering': ['order', 'id'], 'verbose_name': 'item section'}),
        migrations.RenameField('product', 'group', 'section'),
        migrations.AlterField(
            model_name='product', name='section',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT,
                                    related_name='items', to='erp.productsection'),
        ),
        migrations.CreateModel(
            name='ProductCategory',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('name', models.CharField(max_length=80, unique=True)),
                ('order', models.PositiveSmallIntegerField(default=0)),
                ('is_active', models.BooleanField(default=True, verbose_name='In use')),
                ('section', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT,
                                              related_name='categories', to='erp.productsection')),
            ],
            options={'verbose_name': 'item category', 'verbose_name_plural': 'item categories',
                     'ordering': ['order', 'id'], 'abstract': False},
        ),
        migrations.CreateModel(
            name='ProductSubCategory',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('name', models.CharField(max_length=80)),
                ('order', models.PositiveSmallIntegerField(default=0)),
                ('is_active', models.BooleanField(default=True, verbose_name='In use')),
                ('category', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,
                                               related_name='sub_categories', to='erp.productcategory')),
            ],
            options={'verbose_name': 'item sub-category', 'verbose_name_plural': 'item sub-categories',
                     'ordering': ['order', 'id'],
                     'constraints': [models.UniqueConstraint(fields=('category', 'name'),
                                                             name='uniq_product_subcategory')]},
        ),
        migrations.AddField(
            model_name='product', name='category',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT,
                                    related_name='items', to='erp.productcategory'),
        ),
        migrations.AddField(
            model_name='product', name='sub_category',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT,
                                    related_name='items', to='erp.productsubcategory',
                                    verbose_name='Sub-category'),
        ),
        migrations.RunPython(seed_and_place, migrations.RunPython.noop),
    ]
