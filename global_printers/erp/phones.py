"""Mobile numbers are shown in full only to users allowed to see them.

Department Rights -> Security -> Privacy -> "See full mobile numbers" (View).
Or tick "See full mobile numbers" on the user (Users form); that is the only way for Full access users.
Everyone else sees 98••• ••403 in lists, pages, prints and forms.

- CurrentUserMiddleware remembers who is asking, so templates and forms can check without extra arguments.
- {{ value|phone }} (erp_tags) masks a number; `show_phones` (context processor) hides call / WhatsApp links.
- protect_phones(form, 'phone', ...) shows the number masked in a form and, when the masked text comes back
  on save, keeps the number that was there (so it is never overwritten with dots).
"""
import contextvars
import re

from django import forms

from . import rights as access

PAGE = 'see_phones'
MASK = '•'
_current_user = contextvars.ContextVar('erp_current_user', default=None)


class CurrentUserMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        token = _current_user.set(getattr(request, 'user', None))
        try:
            return self.get_response(request)
        finally:
            _current_user.reset(token)


def phones_visible(user=None):
    """True when the user (default: the one making this request) may see full numbers."""
    from .models import user_rights
    from .models.core import base_rights
    user = user or _current_user.get()
    if user is None or not getattr(user, 'is_authenticated', False):
        return True                      # management commands, the shell: nothing to hide from
    profile = getattr(user, 'erp_profile', None)
    if profile is not None and profile.see_phones:   # ticked on the user (Users form)
        return True
    rights = user_rights(user)
    if rights is None:   # Full access: their own / department Security tick still counts
        if profile is None:
            return False
        rights = access.clean_rights(base_rights(profile))
    return access.VIEW in rights.get(PAGE, ())       # Department rights -> Security


def mask_phone(value):
    """'98262 33403' -> '98••• ••403' (first 2 and last 3 digits stay, spacing is kept)."""
    text = str(value or '')
    count = len(re.sub(r'\D', '', text))
    if not text:
        return ''
    if count < 6:
        return MASK * 3
    seen, out = 0, []
    for ch in text:
        if ch.isdigit():
            seen += 1
            out.append(ch if seen <= 2 or seen > count - 3 else MASK)
        else:
            out.append(ch)
    return ''.join(out)


def show_phone(value):
    return value if phones_visible() else mask_phone(value)


class MaskedPhoneInput(forms.TextInput):
    """Text box that shows the number masked to users who may not see it."""
    def format_value(self, value):
        value = super().format_value(value)
        return mask_phone(value) if value and not phones_visible() else value


def protect_phones(form, *names):
    """Mask these phone fields for users who may not see numbers, and keep the saved number when the
    masked text is posted back unchanged. Call at the end of the form's __init__."""
    if phones_visible():
        return
    for name in names:
        field = form.fields.get(name)
        if field is None:
            continue
        field.widget = MaskedPhoneInput(attrs=dict(field.widget.attrs))
        if not form.is_bound:
            continue
        key = form.add_prefix(name)
        if MASK in (form.data.get(key) or ''):
            instance = getattr(form, 'instance', None)
            original = (getattr(instance, name, '') if instance is not None else '') or form.initial.get(name) or ''
            data = form.data.copy()
            data[key] = original
            form.data = data
