"""City becomes a Master Data list (dropdown with "+") for customers, vendors and leads.
Every city typed so far is added to the list once (same spelling in any case = one city) and linked."""
import django.db.models.deletion
from django.db import migrations, models

MODELS = ('customer', 'supplier', 'lead')
RELATED = {'customer': 'customers', 'supplier': 'vendors', 'lead': 'leads'}


def move_cities(apps, schema_editor):
    City = apps.get_model('erp', 'City')
    found = {c.name.lower(): c for c in City.objects.all()}
    for model_name in MODELS:
        Model = apps.get_model('erp', model_name)
        for obj in Model.objects.exclude(city_text=''):
            name = ' '.join(obj.city_text.split())
            if not name:
                continue
            city = found.get(name.lower())
            if city is None:
                city = found[name.lower()] = City.objects.create(name=name, order=len(found) + 1)
            obj.city = city
            obj.save(update_fields=['city'])


def cities_back(apps, schema_editor):
    for model_name in MODELS:
        Model = apps.get_model('erp', model_name)
        for obj in Model.objects.exclude(city=None).select_related('city'):
            obj.city_text = obj.city.name
            obj.save(update_fields=['city_text'])


class Migration(migrations.Migration):

    dependencies = [
        ('erp', '0031_item_many_finishes'),
    ]

    operations = [
        migrations.CreateModel(
            name='City',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('name', models.CharField(max_length=80, unique=True)),
                ('order', models.PositiveSmallIntegerField(default=0)),
                ('is_active', models.BooleanField(default=True, verbose_name='In use')),
            ],
            options={'ordering': ['order', 'id'], 'abstract': False, 'verbose_name_plural': 'cities'},
        ),
    ]
    for _m in MODELS:
        operations += [
            migrations.RenameField(model_name=_m, old_name='city', new_name='city_text'),
            migrations.AddField(
                model_name=_m, name='city',
                field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT,
                                        related_name=RELATED[_m], to='erp.city'),
            ),
        ]
    operations.append(migrations.RunPython(move_cities, cities_back))
    operations += [migrations.RemoveField(model_name=_m, name='city_text') for _m in MODELS]
