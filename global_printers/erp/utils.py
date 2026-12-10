"""Small helpers: Indian number format, amount in words, month maths."""
from datetime import date
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation


def to_decimal(value, default=Decimal('0')):
    try:
        return Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return default


def format_inr(value, decimals=0):
    """12345678.5 -> '1,23,45,679' (Indian grouping: last 3 digits, then pairs)."""
    if value is None or value == '':
        return ''
    number = to_decimal(value)
    quant = Decimal(1).scaleb(-decimals)  # 1, 0.1, 0.01 ...
    number = number.quantize(quant, rounding=ROUND_HALF_UP)
    if number == 0:
        number = abs(number)  # avoid "-0"
    negative = number < 0
    text = f'{abs(number):.{decimals}f}'
    whole, _, frac = text.partition('.')

    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        pairs = []
        while len(head) > 2:
            pairs.insert(0, head[-2:])
            head = head[:-2]
        if head:
            pairs.insert(0, head)
        whole = ','.join(pairs + [tail])

    result = whole + ('.' + frac if frac else '')
    return '-' + result if negative else result


_ONES = ['', 'One', 'Two', 'Three', 'Four', 'Five', 'Six', 'Seven', 'Eight', 'Nine', 'Ten',
         'Eleven', 'Twelve', 'Thirteen', 'Fourteen', 'Fifteen', 'Sixteen', 'Seventeen',
         'Eighteen', 'Nineteen']
_TENS = ['', '', 'Twenty', 'Thirty', 'Forty', 'Fifty', 'Sixty', 'Seventy', 'Eighty', 'Ninety']


def _two_digits(n):
    if n < 20:
        return _ONES[n]
    return (_TENS[n // 10] + ' ' + _ONES[n % 10]).strip()


def _three_digits(n):
    hundreds, rest = divmod(n, 100)
    parts = []
    if hundreds:
        parts.append(_ONES[hundreds] + ' Hundred')
    if rest:
        parts.append(_two_digits(rest))
    return ' '.join(parts)


def amount_in_words(value):
    """9345.60 -> 'Rupees Nine Thousand Three Hundred Forty Six Only' (rounded to the rupee)."""
    n = int(to_decimal(value).quantize(Decimal('1'), rounding=ROUND_HALF_UP))
    if n == 0:
        return 'Rupees Zero Only'
    prefix = 'Minus ' if n < 0 else ''
    return prefix + 'Rupees ' + _indian_words(abs(n)) + ' Only'


def _indian_words(n):
    """Words for a positive whole number using crore / lakh / thousand."""
    parts = []
    crore, n = divmod(n, 10000000)
    lakh, n = divmod(n, 100000)
    thousand, n = divmod(n, 1000)
    if crore:
        parts.append(_indian_words(crore) + ' Crore')
    if lakh:
        parts.append(_two_digits(lakh) + ' Lakh')
    if thousand:
        parts.append(_two_digits(thousand) + ' Thousand')
    if n:
        parts.append(_three_digits(n))
    return ' '.join(parts)


# ---------------- month helpers ----------------

def month_start(d):
    return date(d.year, d.month, 1)


def add_months(d, months):
    """First day of the month `months` away from d's month."""
    index = d.year * 12 + (d.month - 1) + months
    return date(index // 12, index % 12 + 1, 1)


def month_range(d):
    """(first day, first day of next month) for d's month."""
    start = month_start(d)
    return start, add_months(start, 1)


def last_months(d, count=6):
    """First days of the last `count` months, oldest first, ending with d's month."""
    start = month_start(d)
    return [add_months(start, -i) for i in range(count - 1, -1, -1)]
