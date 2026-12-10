"""Department list in Master Data. Users' typed department text moves into the list."""
import django.db.models.deletion
from django.db import migrations, models


def text_to_list(apps, schema_editor):
    Department = apps.get_model('erp', 'Department')
    UserProfile = apps.get_model('erp', 'UserProfile')
    for order, profile in enumerate(UserProfile.objects.exclude(department_text='').order_by('id'), start=1):
        name = profile.department_text.strip()
        if not name:
            continue
        dept = Department.objects.filter(name__iexact=name).first() or Department.objects.create(name=name, order=order)
        profile.department = dept
        profile.save(update_fields=['department'])


def list_to_text(apps, schema_editor):
    UserProfile = apps.get_model('erp', 'UserProfile')
    for profile in UserProfile.objects.exclude(department=None).select_related('department'):
        profile.department_text = profile.department.name
        profile.save(update_fields=['department_text'])


class Migration(migrations.Migration):

    dependencies = [
        ('erp', '0009_lead_details'),
    ]

    operations = [
        migrations.CreateModel(
            name='Department',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('name', models.CharField(max_length=80, unique=True)),
                ('order', models.PositiveSmallIntegerField(default=0)),
                ('is_active', models.BooleanField(default=True, verbose_name='In use')),
            ],
            options={'ordering': ['order', 'id'], 'abstract': False},
        ),
        migrations.RenameField(model_name='userprofile', old_name='department', new_name='department_text'),
        migrations.AddField(
            model_name='userprofile',
            name='department',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT,
                                    related_name='profiles', to='erp.department'),
        ),
        migrations.RunPython(text_to_list, list_to_text),
        migrations.RemoveField(model_name='userprofile', name='department_text'),
    ]
