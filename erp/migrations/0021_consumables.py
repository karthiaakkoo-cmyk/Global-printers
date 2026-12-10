"""Consumables: their own Master Data page (a view of the items in the Consumables section),
"For machine" on items, and the consumable categories a press uses (from the daily work sheets:
bandage, box packing, eyelet punching, polysheet window covers, fevicol, stickers ...)."""

import django.db.models.deletion
from django.db import migrations, models

# category -> sub-categories, all under the Consumables section. Existing names are kept as they are.
CONSUMABLE_TREE = [
    ('Lamination film', ['Gloss', 'Matt']),
    ('Binding material', ['Gum', 'Stitching wire', 'Fevicol', 'Kalikko cloth']),
    ('Envelopes', ['Plain']),
    ('Blankets and rollers', ['Blanket', 'Roller', 'Underlay sheet']),
    ('Packing material', ['Box', 'Tape', 'Rubber band', 'Bandage paper']),
    ('Poly sheet', ['Window cover sheet']),
    ('Stickers and labels', ['Sticker sheet', 'Label']),
    ('Eyelets and pins', ['Eyelet', 'Stapler pin', 'Punch']),
    ('Cleaning', ['Cotton waste', 'Kerosene', 'Wash']),
]


def seed_consumables(apps, schema_editor):
    Section = apps.get_model('erp', 'ItemSection')
    Category = apps.get_model('erp', 'ItemCategory')
    Sub = apps.get_model('erp', 'ItemSubCategory')
    section = Section.objects.filter(name__iexact='Consumables').first()
    if section is None:
        section = Section.objects.create(name='Consumables', order=6)
    order = Category.objects.count()
    for c_name, subs in CONSUMABLE_TREE:
        order += 1
        category = Category.objects.filter(name__iexact=c_name).first()
        if category is None:
            category = Category.objects.create(name=c_name, section=section, order=order)
        elif category.section_id is None:
            category.section = section
            category.save(update_fields=['section'])
        if category.section_id != section.pk:
            continue  # the same name already lives in another section: leave it
        for i, s_name in enumerate(subs, start=1):
            if not Sub.objects.filter(category=category, name__iexact=s_name).exists():
                Sub.objects.create(category=category, name=s_name, order=i)


class Migration(migrations.Migration):

    dependencies = [
        ('erp', '0020_customer_details'),
    ]

    operations = [
        migrations.CreateModel(
            name='Consumable',
            fields=[
            ],
            options={
                'verbose_name': 'consumable',
                'proxy': True,
                'indexes': [],
                'constraints': [],
            },
            bases=('erp.stockitem',),
        ),
        migrations.AddField(
            model_name='stockitem',
            name='machine',
            field=models.ForeignKey(blank=True, help_text='Leave blank if any machine uses it', null=True, on_delete=django.db.models.deletion.PROTECT, related_name='consumables', to='erp.machine', verbose_name='For machine'),
        ),
        migrations.RunPython(seed_consumables, migrations.RunPython.noop),
    ]
