"""Paper becomes a dropdown from a fixed list (erp/models/base.py PAPER_TYPES) on Items and Job orders.
Items: the Consumables link (never filled) is replaced by the list. Job orders: typed paper that matches a name
in the list (any case) takes its spelling; anything else is kept as typed."""
from django.db import migrations, models

from erp.models.base import PAPER_CHOICES, PAPER_TYPES

ALIASES = {'duplex': 'Duplex board', 'ncr': 'Carbonless (NCR)', 'carbonless': 'Carbonless (NCR)',
           'sticker': 'Sticker (chromo)', 'poly': 'Poly sheet', 'non woven': 'Non-woven'}


def tidy_job_paper(apps, schema_editor):
    JobOrder = apps.get_model('erp', 'JobOrder')
    names = {p.lower(): p for p in PAPER_TYPES}
    for job in JobOrder.objects.exclude(paper=''):
        key = job.paper.strip().lower()
        name = names.get(key) or ALIASES.get(key)
        if name and name != job.paper:
            job.paper = name
            job.save(update_fields=['paper'])


class Migration(migrations.Migration):

    dependencies = [
        ('erp', '0034_job_order_gsm'),
    ]

    operations = [
        migrations.RemoveField(model_name='product', name='paper'),
        migrations.AddField(
            model_name='product', name='paper',
            field=models.CharField(blank=True, choices=PAPER_CHOICES, max_length=80, verbose_name='Paper / board'),
        ),
        migrations.AlterField(
            model_name='joborder', name='paper',
            field=models.CharField(blank=True, choices=PAPER_CHOICES, max_length=80),
        ),
        migrations.RunPython(tidy_job_paper, migrations.RunPython.noop),
    ]
