"""Department rights per page and action (erp/rights.py), and a user's own rights.
Old per-module levels ('none' / 'view' / 'edit') become page ticks."""
from django.db import migrations, models

OLD_MODULE_PAGES = {
    'jobs': ['job_orders'], 'costing': ['costing'], 'print': ['print'], 'customers': ['customers'],
    'production': ['job_cards', 'machine_board', 'production_dashboard'],
    'stock': ['stock_movements', 'stock_reorder', 'stock_dashboard'],
    'leads': ['leads', 'lead_source_board', 'leads_dashboard'],
    'purchase': ['purchases', 'supplier_ledger', 'purchase_dashboard'],
    'accounts': ['payments', 'dues'],
}


def to_pages(apps, schema_editor):
    from erp import rights as access
    Department = apps.get_model('erp', 'Department')
    for dept in Department.objects.all():
        old = dept.rights or {}
        if not old or not all(isinstance(v, str) for v in old.values()):
            continue
        new = access.default_rights()
        for module, pages in OLD_MODULE_PAGES.items():
            level = old.get(module, 'edit')
            for key in pages:
                page = access.PAGES[key]
                new[key] = [] if level == 'none' else ['view'] if level == 'view' else list(page.actions)
        dept.rights = access.clean_rights(new) or {'_set': []}
        dept.save(update_fields=['rights'])


class Migration(migrations.Migration):

    dependencies = [
        ('erp', '0012_department_rights'),
    ]

    operations = [
        migrations.AddField(model_name='userprofile', name='rights', field=models.JSONField(blank=True, null=True)),
        migrations.RunPython(to_pages, migrations.RunPython.noop),
    ]
