from django.db import migrations


def single_colour_uses_paper_form(apps, schema_editor):
    """The Single colour offset job card (paper "AB Tech Machine / Heidelberg" Order Form) also asks the paper form
    boxes: 1st-4th copy and Set, like Multi colour offset."""
    ProductType = apps.get_model('erp', 'ProductType')
    ProductType.objects.filter(name__iexact='Single colour offset').update(jc_paper_form=True)


class Migration(migrations.Migration):

    dependencies = [
        ('erp', '0081_producttype_jc_paper_form'),
    ]

    operations = [
        migrations.RunPython(single_colour_uses_paper_form, migrations.RunPython.noop),
    ]
