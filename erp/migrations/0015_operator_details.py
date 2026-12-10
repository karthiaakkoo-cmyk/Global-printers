"""Operator types list, and operator details (code, type, machines, shift, wage, contact)."""

import django.db.models.deletion
from decimal import Decimal
from django.db import migrations, models


def give_codes(apps, schema_editor):
    """Existing operators get OP-001, OP-002 ... in list order."""
    Operator = apps.get_model('erp', 'Operator')
    for n, op in enumerate(Operator.objects.order_by('order', 'id'), start=1):
        op.code = f'OP-{n:03d}'
        op.save(update_fields=['code'])


class Migration(migrations.Migration):

    dependencies = [
        ('erp', '0014_vendor_details'),
    ]

    operations = [
        migrations.CreateModel(
            name='OperatorType',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('name', models.CharField(max_length=80, unique=True)),
                ('order', models.PositiveSmallIntegerField(default=0)),
                ('is_active', models.BooleanField(default=True, verbose_name='In use')),
            ],
            options={
                'ordering': ['order', 'id'],
                'abstract': False,
            },
        ),
        migrations.AddField(
            model_name='operator',
            name='address',
            field=models.TextField(blank=True),
        ),
        migrations.AddField(
            model_name='operator',
            name='alt_mobile',
            field=models.CharField(blank=True, max_length=20, verbose_name='Other mobile'),
        ),
        migrations.AddField(
            model_name='operator',
            name='code',
            field=models.CharField(blank=True, help_text='Leave blank to get the next number (OP-001 ...)', max_length=20, verbose_name='Operator code'),
        ),
        migrations.AddField(
            model_name='operator',
            name='emergency_name',
            field=models.CharField(blank=True, max_length=80, verbose_name='Emergency contact name'),
        ),
        migrations.AddField(
            model_name='operator',
            name='emergency_phone',
            field=models.CharField(blank=True, max_length=20, verbose_name='Emergency contact phone'),
        ),
        migrations.AddField(
            model_name='operator',
            name='experience_years',
            field=models.DecimalField(decimal_places=1, default=Decimal('0'), max_digits=4, verbose_name='Experience (years)'),
        ),
        migrations.AddField(
            model_name='operator',
            name='joining_date',
            field=models.DateField(blank=True, null=True, verbose_name='Joining date'),
        ),
        migrations.AddField(
            model_name='operator',
            name='machines',
            field=models.ManyToManyField(blank=True, help_text='Machines this person can run', related_name='operators', to='erp.machine'),
        ),
        migrations.AddField(
            model_name='operator',
            name='mobile',
            field=models.CharField(blank=True, max_length=20, verbose_name='Mobile'),
        ),
        migrations.AddField(
            model_name='operator',
            name='note',
            field=models.TextField(blank=True, verbose_name='Notes'),
        ),
        migrations.AddField(
            model_name='operator',
            name='shift',
            field=models.CharField(choices=[('general', 'General'), ('day', 'Day'), ('night', 'Night')], default='general', max_length=10),
        ),
        migrations.AddField(
            model_name='operator',
            name='skill',
            field=models.CharField(choices=[('trainee', 'Trainee'), ('skilled', 'Skilled'), ('expert', 'Expert')], default='skilled', max_length=10, verbose_name='Skill level'),
        ),
        migrations.AddField(
            model_name='operator',
            name='wage_rate',
            field=models.DecimalField(decimal_places=2, default=Decimal('0'), max_digits=10, verbose_name='Wage ₹'),
        ),
        migrations.AddField(
            model_name='operator',
            name='wage_type',
            field=models.CharField(choices=[('daily', 'Per day'), ('monthly', 'Per month'), ('piece', 'Per piece / job')], default='daily', max_length=10, verbose_name='Wage type'),
        ),
        migrations.AddField(
            model_name='operator',
            name='operator_type',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='operators', to='erp.operatortype', verbose_name='Operator type'),
        ),
        migrations.RunPython(give_codes, migrations.RunPython.noop),
        migrations.AlterField(
            model_name='operator',
            name='code',
            field=models.CharField(blank=True, help_text='Leave blank to get the next number (OP-001 ...)', max_length=20, unique=True, verbose_name='Operator code'),
        ),
    ]
