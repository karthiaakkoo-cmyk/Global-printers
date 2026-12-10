"""Print Costing form and the extra components list."""
from decimal import Decimal

from django import forms

from ..models import BusinessSettings, CostComponent


EXTRA_ROWS = 6  # extra component rows on the costing page (same as the toolkit)

# --------------------------------------------------------------------------
# Print Costing
# --------------------------------------------------------------------------
def money(label, help_text='', min_value=0):
    return forms.DecimalField(label=label, help_text=help_text, min_value=min_value,
                              max_digits=12, decimal_places=3)


class CostingForm(forms.Form):
    # JOB
    job_name = forms.CharField(label='Job name', max_length=200, help_text='Shows in the quote line')
    quantity = forms.IntegerField(label='Quantity (copies)', min_value=1, help_text='What the customer wants')
    sides = forms.TypedChoiceField(label='Sides printed', choices=[(1, '1'), (2, '2')], coerce=int,
                                   help_text='1 = one side, 2 = both sides')
    ups = forms.IntegerField(label='Copies per sheet (ups)', min_value=1,
                             help_text='How many fit on your printing sheet')
    sheet_width = money('Sheet width inch', 'Printing sheet')
    sheet_height = money('Sheet height inch', 'Printing sheet')
    # PAPER
    gsm = money('Paper GSM')
    paper_rate_per_kg = money('Paper ₹ per kg', 'Sample rate. Set your own.')
    wastage_percent = money('Wastage %', 'Sample rate. Set your own.')
    # PRINTING
    colours = forms.IntegerField(label='Colours per side', min_value=1, max_value=8, help_text='1, 2 or 4')
    plate_cost = money('Plate ₹ each', '0 on a repeat job with old plates')
    printing_rate = money('Printing ₹ per 1,000 impressions per colour', 'Sample rate. Set your own.')
    make_ready = money('Make-ready ₹ per job', 'Washing, setting')
    # FINISHING AND OTHER
    lamination_rate = money('Lamination ₹ per sheet side', 'Sample rate. Set your own.')
    lamination_sides = forms.TypedChoiceField(label='Sides laminated', choices=[(0, '0'), (1, '1'), (2, '2')],
                                              coerce=int, help_text='0, 1 or 2')
    cutting_rate = money('Cutting ₹ per 1,000 copies', 'Sample rate. Set your own.')
    folding_rate = money('Folding / creasing ₹ per 1,000 copies', '0 if none')
    binding_rate = money('Binding / pinning ₹ per copy', 'Books, bill books')
    design_cost = money('Design ₹', '0 if the customer gives the file')
    delivery_cost = money('Packing + delivery ₹')
    # PRICE
    overhead_percent = money('Overhead %', 'Rent, power, office')
    profit_percent = money('Profit % on cost', 'Sample rate. Set your own.')
    gst_percent = money('GST %', 'Check with your CA.')

    SECTIONS = [
        ('Job', ['job_name', 'quantity', 'sides', 'ups', 'sheet_width', 'sheet_height']),
        ('Paper', ['gsm', 'paper_rate_per_kg', 'wastage_percent']),
        ('Printing', ['colours', 'plate_cost', 'printing_rate', 'make_ready']),
        ('Finishing and other', ['lamination_rate', 'lamination_sides', 'cutting_rate', 'folding_rate',
                                 'binding_rate', 'design_cost', 'delivery_cost']),
        ('Price', ['overhead_percent', 'profit_percent', 'gst_percent']),
    ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for i in range(EXTRA_ROWS):
            self.fields[f'extra_name_{i}'] = forms.CharField(required=False, max_length=60)
            self.fields[f'extra_amount_{i}'] = forms.DecimalField(required=False, min_value=0, max_digits=12,
                                                                  decimal_places=3)
            self.fields[f'extra_per_{i}'] = forms.ChoiceField(required=False, choices=CostComponent.CHARGED_PER)

    @staticmethod
    def initial_values():
        """Starting values: a sample job + your saved default rates + saved extra components."""
        s = BusinessSettings.load()
        values = {
            'job_name': 'Brochure A4, 4 colour both sides', 'quantity': 5000, 'sides': 2, 'ups': 2,
            'sheet_width': Decimal('18'), 'sheet_height': Decimal('23'), 'gsm': Decimal('130'), 'colours': 4,
            'lamination_sides': 0,
            'gst_percent': s.gst_percent,
        }
        for name in ['paper_rate_per_kg', 'wastage_percent', 'plate_cost', 'printing_rate', 'make_ready',
                     'lamination_rate', 'cutting_rate', 'folding_rate', 'binding_rate', 'design_cost',
                     'delivery_cost', 'overhead_percent', 'profit_percent']:
            values[name] = getattr(s, name)
        for i, comp in enumerate(CostComponent.objects.all()[:EXTRA_ROWS]):
            values[f'extra_name_{i}'] = comp.name
            values[f'extra_amount_{i}'] = comp.amount
            values[f'extra_per_{i}'] = comp.charged_per
        return values

    def sections(self):
        return [(title, [self[name] for name in names]) for title, names in self.SECTIONS]

    def extra_rows(self):
        return [(self[f'extra_name_{i}'], self[f'extra_amount_{i}'], self[f'extra_per_{i}'])
                for i in range(EXTRA_ROWS)]

    def calc_input(self):
        """Cleaned data in the shape costing.calculate() expects."""
        d = dict(self.cleaned_data)
        d['extras'] = []
        for i in range(EXTRA_ROWS):
            amount = d.get(f'extra_amount_{i}')
            if amount:
                d['extras'].append((d.get(f'extra_name_{i}') or f'Extra {i + 1}', amount,
                                    d.get(f'extra_per_{i}') or CostComponent.PER_JOB))
        return d
