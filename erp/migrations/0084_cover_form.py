from django.db import migrations, models


def cover_form_on(apps, schema_editor):
    """Cover: the job card asks Multi / Single colour; no Binding details (the paper Cover form has none)."""
    ProductType = apps.get_model('erp', 'ProductType')
    ProductType.objects.filter(name__iexact='Cover').update(jc_cover_form=True, jc_binding=False)


class Migration(migrations.Migration):

    dependencies = [
        ('erp', '0083_product_type_cover'),
    ]

    operations = [
        migrations.AddField(
            model_name='producttype',
            name='jc_cover_form',
            field=models.BooleanField(default=False, help_text='On: the job card also asks Multi colour / Single colour, like the paper Cover Job Order Form', verbose_name='Job card: cover form boxes'),
        ),
        migrations.AddField(
            model_name='jobcard',
            name='print_colour',
            field=models.CharField(blank=True, choices=[('multi', 'Multi colour'), ('single', 'Single colour')], max_length=10, verbose_name='Print colour'),
        ),
        migrations.RunPython(cover_form_on, migrations.RunPython.noop),
    ]
