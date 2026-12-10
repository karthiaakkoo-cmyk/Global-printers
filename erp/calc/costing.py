"""
Print Costing: the same formulas as the toolkit's "Print Costing" tab.

    sheets      = ceil(quantity / ups x (1 + wastage%))
    paper kg    = sheets x width x height (inch -> m2) x GSM / 1000
    paper       = paper kg x paper rate
    impressions = sheets x sides
    plates      = colours x sides x plate rate
    printing    = impressions / 1000 x colours x printing rate + make-ready
    lamination  = sheets x sides laminated x lamination rate
    finishing   = qty/1000 x cutting + qty/1000 x folding + qty x binding
    extras      = each component x (copies, sheets, copies/1000 or 1 job)
    overhead    = overhead% of everything above
    total cost  = everything above + overhead
    price       = total cost x (1 + profit%)        (before GST)
    rate/copy   = price / quantity
"""
from decimal import ROUND_CEILING, ROUND_HALF_UP, Decimal

from ..models import CostComponent
from ..utils import format_inr

SQ_INCH_TO_SQ_M = Decimal('0.00064516')
D0 = Decimal('0')
D1000 = Decimal('1000')
D100 = Decimal('100')


def extra_cost(amount, charged_per, quantity, sheets):
    if charged_per == CostComponent.PER_COPY:
        return amount * quantity
    if charged_per == CostComponent.PER_SHEET:
        return amount * sheets
    if charged_per == CostComponent.PER_1000:
        return amount * quantity / D1000
    return amount  # per job


def calculate(d):
    """
    `d` is a dict of cleaned values (Decimals / ints) from CostingForm,
    plus d['extras'] = [(name, amount, charged_per), ...].
    Returns a dict of results (Decimals).
    """
    qty = Decimal(d['quantity'])
    ups = Decimal(d['ups'])
    sides = Decimal(d['sides'])
    colours = Decimal(d['colours'])

    sheets = (qty / ups * (1 + d['wastage_percent'] / D100)).to_integral_value(rounding=ROUND_CEILING)
    paper_kg = sheets * d['sheet_width'] * d['sheet_height'] * SQ_INCH_TO_SQ_M * d['gsm'] / D1000
    impressions = sheets * sides

    paper = paper_kg * d['paper_rate_per_kg']
    plates = colours * sides * d['plate_cost']
    printing = impressions / D1000 * colours * d['printing_rate'] + d['make_ready']
    lamination = sheets * Decimal(d['lamination_sides']) * d['lamination_rate']
    finishing = qty / D1000 * d['cutting_rate'] + qty / D1000 * d['folding_rate'] + qty * d['binding_rate']
    design_delivery = d['design_cost'] + d['delivery_cost']

    extras = []
    for name, amount, per in d.get('extras', []):
        cost = extra_cost(amount, per, qty, sheets)
        extras.append({'name': name, 'amount': amount, 'charged_per': per, 'cost': cost})
    extras_total = sum((e['cost'] for e in extras), D0)

    subtotal = paper + plates + printing + lamination + finishing + design_delivery + extras_total
    overhead = subtotal * d['overhead_percent'] / D100
    total_cost = subtotal + overhead

    price = total_cost * (1 + d['profit_percent'] / D100)
    rate_per_copy = price / qty
    gst = price * d['gst_percent'] / D100

    result = {
        'sheets': sheets,
        'paper_kg': paper_kg,
        'impressions': impressions,
        'paper': paper,
        'plates': plates,
        'printing': printing,
        'lamination': lamination,
        'finishing': finishing,
        'design_delivery': design_delivery,
        'extras': extras,
        'extras_total': extras_total,
        'overhead': overhead,
        'total_cost': total_cost,
        'price': price,
        'rate_per_copy': rate_per_copy,
        'rate_per_1000': rate_per_copy * D1000,
        'gst': gst,
        'total_with_gst': price + gst,
        'profit': price - total_cost,
    }
    result['quote_line'] = quote_line(d, result)
    return result


def quote_line(d, r):
    rate = r['rate_per_copy'].quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
    gsm = d['gsm'].normalize()
    return (f"{d['job_name']}: {format_inr(d['quantity'])} copies, {gsm:f} gsm, "
            f"{d['colours']} colour, Rs {rate} per copy, total Rs {format_inr(r['price'])} + GST")
