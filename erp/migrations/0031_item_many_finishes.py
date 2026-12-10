"""Items: Finishing takes many values (pick all that apply, inside the field).
The one finishing each item had is kept."""
from django.db import migrations, models


def copy_finishing(apps, schema_editor):
    Product = apps.get_model('erp', 'Product')
    for item in Product.objects.exclude(finishing_old=None):
        item.finishing.add(item.finishing_old_id)


def copy_back(apps, schema_editor):
    Product = apps.get_model('erp', 'Product')
    for item in Product.objects.all():
        item.finishing_old = item.finishing.order_by('order', 'id').first()
        item.save(update_fields=['finishing_old'])


class Migration(migrations.Migration):

    dependencies = [
        ('erp', '0030_business_logo'),
    ]

    operations = [
        # 1. move the old single choice out of the way (and free the "items" name on Finish)
        migrations.AlterField(
            model_name='product', name='finishing',
            field=models.ForeignKey(blank=True, null=True, on_delete=models.PROTECT, related_name='+', to='erp.finish',
                                    verbose_name='Finishing'),
        ),
        migrations.RenameField(model_name='product', old_name='finishing', new_name='finishing_old'),
        # 2. the new many-values field
        migrations.AddField(
            model_name='product', name='finishing',
            field=models.ManyToManyField(blank=True, help_text='Pick all that apply: lamination, die cut, numbering, binding ...',
                                         related_name='items', to='erp.finish', verbose_name='Finishing'),
        ),
        # 3. keep what each item had, then drop the old field
        migrations.RunPython(copy_finishing, copy_back),
        migrations.RemoveField(model_name='product', name='finishing_old'),
    ]
