from django.db import migrations, models


def multicolour_uses_paper_form(apps, schema_editor):
    """The Multi colour offset job card also asks the paper Job Order Form boxes (1st-4th copy and set)."""
    ProductType = apps.get_model('erp', 'ProductType')
    ProductType.objects.filter(name__iexact='Multi colour offset').update(jc_paper_form=True)


class Migration(migrations.Migration):

    dependencies = [
        ('erp', '0080_quotation_job_card_boxes'),
    ]

    operations = [
        migrations.AddField(
            model_name='producttype',
            name='jc_paper_form',
            field=models.BooleanField(default=False, help_text='On: the job card also asks 1st-4th copy and Set, like the paper Job Order Form (e.g. Multi colour offset)', verbose_name='Job card: paper form boxes'),
        ),
        migrations.RunPython(multicolour_uses_paper_form, migrations.RunPython.noop),
    ]
