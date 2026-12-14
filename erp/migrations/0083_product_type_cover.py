from django.db import migrations


def add_cover(apps, schema_editor):
    """Product type for covers and envelopes (kraft, white, window covers ...). Every job card section shown;
    no paper form boxes (1st-4th copy, set)."""
    ProductType = apps.get_model('erp', 'ProductType')
    if ProductType.objects.filter(name__iexact='Cover').exists():
        return
    last = ProductType.objects.order_by('-order').values_list('order', flat=True).first() or 0
    ProductType.objects.create(name='Cover', description='Covers and envelopes: kraft, white and window covers',
                               order=last + 1)


class Migration(migrations.Migration):

    dependencies = [
        ('erp', '0082_single_colour_paper_form'),
    ]

    operations = [
        migrations.RunPython(add_cover, migrations.RunPython.noop),
    ]
