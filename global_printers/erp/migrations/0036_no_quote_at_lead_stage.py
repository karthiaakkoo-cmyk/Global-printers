"""Leads: no "Quote sent" stage. Quotes go out only after a lead becomes a customer (Job order status Quote).
Leads that were at Quote sent move to Negotiation."""
from django.db import migrations, models


def to_negotiation(apps, schema_editor):
    apps.get_model('erp', 'Lead').objects.filter(stage='quote_sent').update(stage='negotiation')


class Migration(migrations.Migration):

    dependencies = [
        ('erp', '0035_paper_dropdowns'),
    ]

    operations = [
        migrations.RunPython(to_negotiation, migrations.RunPython.noop),
        migrations.AlterField(
            model_name='lead', name='stage',
            field=models.CharField(choices=[('new', 'New'), ('contacted', 'Contacted'), ('negotiation', 'Negotiation'),
                                            ('won', 'Won'), ('lost', 'Lost')], default='new', max_length=12),
        ),
    ]
