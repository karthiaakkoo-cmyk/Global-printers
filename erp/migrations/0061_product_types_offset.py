from django.db import migrations

# Product types named like the printing machine types: Multi colour offset, Single colour offset ...
ROWS = [
    ('Multi colour offset', 'Offset 4 colour / multicolour: brochures, calendars, cartons, covers'),
    ('Single colour offset', 'Offset 1-2 colour: bill books, letterheads, notices'),
    ('Mini offset', 'AB Dick / small offset: short runs, pads, forms'),
    ('Digital print', 'Short runs on the digital press: visiting cards, samples'),
    ('Screen print', 'Screen printing table: carry bags, stickers, specials'),
    ('Flex / Vinyl', 'Banners, boards and vinyl stickers'),
    ('Outsourced', 'Made outside and sold by us'),
]


def update(apps, schema_editor):
    ProductType = apps.get_model('erp', 'ProductType')
    if not ProductType.objects.filter(name='Multi colour offset').exists():
        ProductType.objects.filter(name='Offset print').update(name='Multi colour offset')
    for order, (name, description) in enumerate(ROWS, start=1):
        obj, _ = ProductType.objects.get_or_create(name=name, defaults={'description': description})
        obj.order, obj.description = order, description
        obj.save(update_fields=['order', 'description'])


class Migration(migrations.Migration):
    dependencies = [('erp', '0060_product_types_seed')]
    operations = [migrations.RunPython(update, migrations.RunPython.noop)]
