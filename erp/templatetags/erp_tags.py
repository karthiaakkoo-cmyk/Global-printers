"""Template filters: {{ value|inr }} -> 1,23,456   {{ value|inr:2 }} -> 1,23,456.00"""
from django import template

from ..phones import show_phone
from ..utils import format_inr

register = template.Library()


@register.filter
def inr(value, decimals=0):
    return format_inr(value, int(decimals))


@register.filter
def pct(value):
    """18.00 -> 18"""
    try:
        return f'{value.normalize():f}'
    except AttributeError:
        return value


@register.filter
def qty(value):
    """Stock quantity: Indian grouping, decimals only when needed. 4978.000 -> 4,978   2.500 -> 2.5"""
    if value is None or value == '':
        return ''
    text = format_inr(value, 3)
    if '.' in text:
        text = text.rstrip('0').rstrip('.')
    return text


@register.filter
def basename(value):
    """Uploaded file name without its folder: 'vendors/documents/gst.pdf' -> 'gst.pdf'"""
    return str(getattr(value, 'name', value) or '').replace('\\', '/').rsplit('/', 1)[-1]


@register.filter
def who(user):
    """A user's full name, else the login name, else a dash."""
    if not user:
        return '—'
    return user.get_full_name() or user.username


@register.filter
def phone(value):
    """Mobile number in full, or 98••• ••403 for users without "See full mobile numbers" (erp/phones.py)."""
    return show_phone(value)


@register.filter
def duration_hm(secs):
    """Seconds -> "1 h 25 m" (machine timer on the Printing screen)."""
    try:
        secs = int(secs)
    except (TypeError, ValueError):
        return '0 m'
    h, m = divmod(secs // 60, 60)
    return f'{h} h {m} m' if h else f'{m} m'
