# Job card layout moves from Product types to its own menu (Master > Job card layout), per Product type + Job type.

import django.db.models.deletion
from django.db import migrations, models


def move_layouts(apps, schema_editor):
    """Each product type's saved job card layout becomes its "All job types" layout (Master > Job card layout)."""
    ProductType, JobCardLayout = apps.get_model('erp', 'ProductType'), apps.get_model('erp', 'JobCardLayout')
    for t in ProductType.objects.all():
        if t.jc_layout:
            layout = {g: [r for r in rows if isinstance(r, dict) and r.get('key') != 'job_kind']
                      for g, rows in t.jc_layout.items()}
            JobCardLayout.objects.create(product_type=t, job_type=None, layout=layout)


def back_layouts(apps, schema_editor):
    ProductType, JobCardLayout = apps.get_model('erp', 'ProductType'), apps.get_model('erp', 'JobCardLayout')
    for l in JobCardLayout.objects.filter(job_type__isnull=True):
        ProductType.objects.filter(pk=l.product_type_id).update(jc_layout=l.layout)


class Migration(migrations.Migration):

    dependencies = [
        ('erp', '0101_product_type_job_types'),
    ]

    operations = [
        migrations.CreateModel(
            name='JobCardLayout',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('layout', models.JSONField(blank=True, default=dict, verbose_name='Job card layout')),
                ('job_type', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name='jc_layouts', to='erp.jobtype', verbose_name='Job type')),
                ('product_type', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='jc_layouts', to='erp.producttype', verbose_name='Product type')),
            ],
            options={
                'constraints': [models.UniqueConstraint(fields=('product_type', 'job_type'), name='uniq_jc_layout'), models.UniqueConstraint(condition=models.Q(('job_type__isnull', True)), fields=('product_type',), name='uniq_jc_layout_all_kinds')],
            },
        ),
        migrations.RunPython(move_layouts, back_layouts),
        migrations.RemoveField(
            model_name='producttype',
            name='jc_layout',
        ),
    ]
