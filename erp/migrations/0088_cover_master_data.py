"""Cover sizes and cover papers from the press's cover chart (covers per sheet and die size) and the
Cover Stock Details sheet (papers and sizes kept)."""
from django.db import migrations

# size, covers per White / Buff sheet (58.5 x 91), covers per Kraft sheet (91 x 117), die size
SIZES = [
    ('6.75 x 4.25', 11, 22, '8.25 x 8.75'),
    ('9 x 4', 8, 16, '10.5 x 8.5'),
    ('9 x 6', 6, 12, '10.5 x 12.5'),
    ('9.5 x 6.5', None, None, ''),
    ('9 x 7', None, None, ''),
    ('10.5 x 4.5', 6, 15, '12 x 9.25'),
    ('11 x 5', 6, 12, '12.7 x 10.5'),
    ('12 x 5', 4, 10, '13.2 x 10.5'),
    ('10 x 8', 3, 8, '12 x 16.5'),
    ('12 x 10', 2, 5, '14.5 x 20.5'),
    ('13 x 10', 2, 5, '15 x 20.5'),
    ('14 x 10', 2, 4, '17 x 20.5'),
    ('15 x 11', 2, 4, '18 x 23'),
    ('16 x 12', 1, 3, '18 x 25'),
    ('15.5 x 12.5', 1, 3, '18 x 26'),
    ('17.5 x 14.5', None, None, ''),
    ('18 x 14', 1, 2, '29 x 20.5'),
    ('3.5 x 2.75', 32, None, '4.5 x 5.75'),
]

# paper, the sheet it is cut from
PAPERS = [
    ('White 70 gsm', 'white'), ('Buff 70 gsm', 'white'), ('Kraft 70 gsm', 'kraft'), ('White 80 gsm', 'white'),
    ('White 32 kg', 'white'), ('Manila cover', 'white'), ('Window cover', 'white'),
    ('Vibuthi cover White', 'white'), ('Vibuthi cover Pink', 'white'), ('Vibuthi cover Yellow', 'white'),
    ('Vibuthi cover Blue', 'white'),
]


def load(apps, schema_editor):
    CoverSize = apps.get_model('erp', 'CoverSize')
    CoverPaper = apps.get_model('erp', 'CoverPaper')
    for n, (name, white, kraft, die) in enumerate(SIZES, 1):
        CoverSize.objects.update_or_create(name=name, defaults={
            'ups_white': white, 'ups_kraft': kraft, 'die_size': die, 'order': n})
    for n, (name, sheet) in enumerate(PAPERS, 1):
        CoverPaper.objects.update_or_create(name=name, defaults={'sheet': sheet, 'order': n})


class Migration(migrations.Migration):
    dependencies = [('erp', '0087_cover_sizes_stock')]
    operations = [migrations.RunPython(load, migrations.RunPython.noop)]
