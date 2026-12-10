from django.db import migrations

# Starting job types. Columns: Design, Printing, Cutting, Binding, Packing (change them on the Job types page).
ROWS = [
    ('PRODUCTION', True, True, True, True, True),
    ('REPRINT', False, True, True, True, True),
    ('SAMPLE', True, True, True, False, False),
    ('STICKER', True, True, True, False, True),
]


def add(apps, schema_editor):
    JobType = apps.get_model('erp', 'JobType')
    for order, (name, design, printing, cutting, binding, packing) in enumerate(ROWS, start=1):
        JobType.objects.get_or_create(name=name, defaults={
            'order': order, 'design': design, 'printing': printing, 'cutting': cutting,
            'binding': binding, 'packing': packing})


class Migration(migrations.Migration):
    dependencies = [('erp', '0055_job_types')]
    operations = [migrations.RunPython(add, migrations.RunPython.noop)]
