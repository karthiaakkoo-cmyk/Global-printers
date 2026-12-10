from django.db import migrations

ROWS = [
    ('Offset print', 'Plates on the offset machine: bill books, notices, covers, brochures'),
    ('Digital print', 'Short runs on the digital machine: visiting cards, samples'),
    ('Screen print', 'Screen printing table: carry bags, stickers, specials'),
    ('Flex / Vinyl', 'Banners, boards and vinyl stickers'),
    ('Outsourced', 'Made outside and sold by us'),
]


def add(apps, schema_editor):
    ProductType = apps.get_model('erp', 'ProductType')
    for order, (name, description) in enumerate(ROWS, start=1):
        ProductType.objects.get_or_create(name=name, defaults={'order': order, 'description': description})


class Migration(migrations.Migration):
    dependencies = [('erp', '0059_product_types')]
    operations = [migrations.RunPython(add, migrations.RunPython.noop)]
