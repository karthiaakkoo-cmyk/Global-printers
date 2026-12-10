"""Shared pieces for every model module."""
from decimal import Decimal

from django.db import models

ZERO = Decimal('0')

# Paper / board kinds for the Paper dropdowns (Items and Job orders). A fixed list: add a name here to show it.
PAPER_TYPES = [
    'Maplitho', 'Art paper', 'Art paper (matt)', 'Art card', 'Bond', 'Copier paper', 'Newsprint', 'Cream wove',
    'Chromo paper', 'Kraft paper', 'Butter paper', 'Tissue paper', 'Carbonless (NCR)', 'Ivory card',
    'Textured card', 'Duplex board', 'Grey board', 'SBS board', 'FBB board', 'Sticker (chromo)',
    'Sticker (PVC / vinyl)', 'PVC sheet', 'Poly sheet', 'Non-woven',
]
PAPER_CHOICES = [(p, p) for p in PAPER_TYPES]


class _NamedList(models.Model):
    """A simple typed list (Machines / Operators tab)."""
    name = models.CharField(max_length=80, unique=True)
    order = models.PositiveSmallIntegerField(default=0)
    is_active = models.BooleanField('In use', default=True)

    class Meta:
        abstract = True
        ordering = ['order', 'id']

    def __str__(self):
        return self.name
