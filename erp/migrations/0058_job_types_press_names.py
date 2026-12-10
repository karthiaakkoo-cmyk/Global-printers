from django.db import migrations

# Job types named after the press's own work. Columns: Design, Printing, Cutting, Binding, Packing.
OLD = ['PRODUCTION', 'REPRINT', 'SAMPLE', 'STICKER']
ROWS = [
    ('Bill book / Pad', True, True, True, True, True),
    ('Notice / Pamphlet', True, True, True, False, True),
    ('Cover / Envelope', True, True, True, True, True),
    ('Visiting card', True, True, True, False, True),
    ('Invitation / Wedding card', True, True, True, False, True),
    ('Calendar', True, True, True, True, True),
    ('Brochure / Booklet', True, True, True, True, True),
    ('Sticker / Label', True, True, True, False, True),
    ('Repeat job (old design)', False, True, True, True, True),
]


def rename(apps, schema_editor):
    JobType = apps.get_model('erp', 'JobType')
    JobType.objects.filter(name__in=OLD, job_cards__isnull=True).delete()
    for order, (name, design, printing, cutting, binding, packing) in enumerate(ROWS, start=1):
        JobType.objects.get_or_create(name=name, defaults={
            'order': order, 'design': design, 'printing': printing, 'cutting': cutting,
            'binding': binding, 'packing': packing})


class Migration(migrations.Migration):
    dependencies = [('erp', '0057_jobcard_job_kind')]
    operations = [migrations.RunPython(rename, migrations.RunPython.noop)]
