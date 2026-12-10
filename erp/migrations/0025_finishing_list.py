"""Item finishing becomes a dropdown (Finishing types list, "+" adds one). The typed text of each item is
moved over: its first value (before a comma) becomes the item's finishing type."""

import django.db.models.deletion
from django.db import migrations, models

# From the daily work sheets: water coat, lamination, dye cut, window covers, numbering, perforation,
# binding, folding, pasting, punching, eyelet, scoring
FINISHES = ['Water coat', 'Lamination gloss', 'Lamination matt', 'Die cut', 'Window (poly sheet)', 'Numbering',
            'Perforation', 'Binding', 'Folding', 'Pasting', 'Punching', 'Eyelet', 'Scoring']


def text_to_list(apps, schema_editor):
    Finish = apps.get_model('erp', 'Finish')
    Product = apps.get_model('erp', 'Product')
    for i, name in enumerate(FINISHES, start=1):
        Finish.objects.get_or_create(name=name, defaults={'order': i})
    top = len(FINISHES)
    for item in Product.objects.exclude(finishing=''):
        first = item.finishing.split(',')[0].strip()[:80]
        if not first:
            continue
        finish = Finish.objects.filter(name__iexact=first).first()
        if finish is None:
            top += 1
            finish = Finish.objects.create(name=first, order=top)
        item.finish_new = finish
        item.save(update_fields=['finish_new'])


def list_to_text(apps, schema_editor):
    Product = apps.get_model('erp', 'Product')
    for item in Product.objects.filter(finish_new__isnull=False).select_related('finish_new'):
        item.finishing = item.finish_new.name
        item.save(update_fields=['finishing'])


class Migration(migrations.Migration):

    dependencies = [
        ('erp', '0024_product_machine_label'),
    ]

    operations = [
        migrations.CreateModel(
            name='Finish',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('name', models.CharField(max_length=80, unique=True)),
                ('order', models.PositiveSmallIntegerField(default=0)),
                ('is_active', models.BooleanField(default=True, verbose_name='In use')),
            ],
            options={'verbose_name': 'finishing type', 'ordering': ['order', 'id'], 'abstract': False},
        ),
        migrations.AddField(
            model_name='product', name='finish_new',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT,
                                    related_name='+', to='erp.finish'),
        ),
        migrations.RunPython(text_to_list, list_to_text),
        migrations.RemoveField(model_name='product', name='finishing'),
        migrations.RenameField(model_name='product', old_name='finish_new', new_name='finishing'),
        migrations.AlterField(
            model_name='product', name='finishing',
            field=models.ForeignKey(blank=True, help_text='Water coat, lamination, die cut, numbering ...', null=True,
                                    on_delete=django.db.models.deletion.PROTECT, related_name='items',
                                    to='erp.finish', verbose_name='Finishing'),
        ),
    ]
