"""Leads already Won become customers (same rule as Lead.make_customer): the customer with the same
name is linked, else a new customer is added."""
import re

from django.db import migrations


def won_leads_to_customers(apps, schema_editor):
    Lead = apps.get_model('erp', 'Lead')
    Customer = apps.get_model('erp', 'Customer')
    for lead in Lead.objects.filter(stage='won', customer__isnull=True).select_related('district').order_by('date', 'id'):
        name = re.sub(r'\s*\(\d+\)$', '', lead.company or lead.name).strip()
        customer = Customer.objects.filter(name__iexact=name).first()
        if customer is None:
            customer = Customer.objects.create(
                name=name, city=lead.city or (lead.district.name if lead.district_id else ''),
                phone=lead.phone, gstin=lead.gstin)
        Lead.objects.filter(pk=lead.pk).update(customer=customer)


class Migration(migrations.Migration):

    dependencies = [
        ('erp', '0018_auto_codes_not_editable'),
    ]

    operations = [
        migrations.RunPython(won_leads_to_customers, migrations.RunPython.noop),
    ]
