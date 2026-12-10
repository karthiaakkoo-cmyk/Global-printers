from django.db import migrations

PAPERS = [
    'Maplitho', 'Art paper', 'Art paper (matt)', 'Art card', 'Bond', 'Copier paper', 'Newsprint', 'Cream wove',
    'Chromo paper', 'Kraft paper', 'Butter paper', 'Tissue paper', 'Carbonless (NCR)', 'Ivory card',
    'Textured card', 'Duplex board', 'Grey board', 'SBS board', 'FBB board', 'Sticker (chromo)',
    'Sticker (PVC / vinyl)', 'PVC sheet', 'Poly sheet', 'Non-woven',
]


def add(apps, schema_editor):
    """The old fixed paper list, plus any other paper already typed on items / quotations."""
    PaperType = apps.get_model('erp', 'PaperType')
    names = list(PAPERS)
    for model in ('Product', 'JobOrder'):
        for value in apps.get_model('erp', model).objects.exclude(paper='').values_list('paper', flat=True).distinct():
            if value.strip() and value.strip().lower() not in {n.lower() for n in names}:
                names.append(value.strip())
    for order, name in enumerate(names, start=1):
        PaperType.objects.get_or_create(name=name, defaults={'order': order})


class Migration(migrations.Migration):
    dependencies = [('erp', '0066_paper_types')]
    operations = [migrations.RunPython(add, migrations.RunPython.noop)]
