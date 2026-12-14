"""Department Rights screen: tick what a department (or one user) may open and do.

Left: modules with how much is switched on. Right: a matrix of the module's pages against
View / Create / Update / Delete / Status (see erp/rights.py).
Saved as {page_key: [actions]} on the Department, or on one user's profile ("Rights for: <user>").
"""
from django.contrib import messages
from django.contrib.auth.models import User
from django.db.models import Count
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.http import urlencode

from .. import rights as access
from ..models import Department, UserProfile, erp_permission
from ..models.core import base_rights
from .common import staff_required

EMPTY = {'_set': []}  # saved "everything unticked" (an empty dict would mean "not set yet")
ACTIONS = [access.VIEW, access.CREATE, access.UPDATE, access.DELETE, access.STATUS]


def _int(value):
    return int(value) if str(value or '').isdigit() else None


# The permission cards, laid out like the menu bar: (card, icon, [(group, module key or [page keys])]).
# A module key brings that module's own groups. Pages not placed here go to the last card.
CARDS = [
    ('Master Creation', 'database', 'master'),
    ('Job Card', 'gear', [('Quotations', ['job_orders', 'costing', 'print']),
                          ('Job cards', ['job_cards', 'machine_board']),
                          ('Department screens', ['designer_desk', 'printing_desk', 'cutting_desk', 'binding_desk',
                                                  'packing_desk', 'delivery_desk']),
                          ('Outsource work', ['outsource'])]),
    ('Consumable', 'cart', [('Purchase', ['purchase_orders', 'purchases', 'supplier_ledger']),
                            ('Stock', ['stock_movements', 'consumption', 'stock_ledger', 'stock_reorder']),
                            ('Job flow', ['inward', 'requirements', 'issue_desk', 'material_approval', 'bill_desk'])]),
    ('Dashboard', 'dashboard', 'dashboard'),
    ('Sales & CRM', 'phone', 'leads'),
    ('Finance & Accounts', 'wallet', 'accounts'),
    ('Security', 'alert', 'security'),
]


def _row(p, have):
    cells = [{'key': a, 'label': access.ACTION_LABELS[a], 'on': a in have} for a in ACTIONS if a in p.actions]
    return {'key': p.key, 'label': p.label, 'cells': cells, 'on': bool(have), 'many': len(cells) > 1}


def _cards(current):
    """Permission cards: groups of page rows, each with its action chips."""
    mods = {m.key: m for m in access.MODULES}
    placed, cards = set(), []
    for label, icon, spec in CARDS:
        groups = ([(g.label, [p.key for p in g.pages]) for g in mods[spec].groups] if isinstance(spec, str) else spec)
        out = []
        for glabel, keys in groups:
            rows = [_row(access.PAGES[k], current.get(k, [])) for k in keys if k in access.PAGES and k not in placed]
            placed.update(r['key'] for r in rows)
            if rows:
                out.append({'label': glabel, 'pages': rows})
        cards.append({'label': label, 'icon': icon, 'groups': out})
    rest = [_row(p, current.get(p.key, [])) for p in access.PAGES.values() if p.key not in placed]
    if rest:
        cards[-1]['groups'].append({'label': 'Other', 'pages': rest})
    for c in cards:
        pages = [r for g in c['groups'] for r in g['pages']]
        c['on'], c['total'] = sum(1 for r in pages if r['on']), len(pages)
        c['acts_on'] = sum(1 for r in pages for cell in r['cells'] if cell['on'])
        c['acts_total'] = sum(len(r['cells']) for r in pages)
        c['pct'] = round(c['acts_on'] * 100 / c['acts_total']) if c['acts_total'] else 0
    return cards


def _modules(current):
    """Modules with their groups and a matrix row per page (one cell per action, None if not used)."""
    modules = []
    for m in access.MODULES:
        groups, on, total = [], 0, 0
        for g in m.groups:
            pages = []
            for p in g.pages:
                have = current.get(p.key, [])
                cells = [{'key': a, 'label': access.ACTION_LABELS[a], 'on': a in have} if a in p.actions else None
                         for a in ACTIONS]
                on += sum(1 for a in p.actions if a in have)
                total += len(p.actions)
                pages.append({'key': p.key, 'label': p.label, 'cells': cells})
            groups.append({'key': f'{m.key}-{g.key}', 'label': g.label, 'pages': pages})
        modules.append({'key': m.key, 'label': m.label, 'icon': m.icon, 'groups': groups, 'on': on, 'total': total,
                        'pct': round(on * 100 / total) if total else 0})
    return modules


@staff_required(full_access=True)
def my_phones(request):
    """The owner's own switch on the rights page: show / hide full mobile numbers to me (POST)."""
    if request.method == 'POST':
        profile, _ = UserProfile.objects.get_or_create(
            user=request.user, defaults={'permission': UserProfile.FULL, 'mobile': ''})
        profile.see_phones = request.POST.get('show') == '1'
        profile.save(update_fields=['see_phones'])
        messages.success(request, 'Full mobile numbers are now shown to you.' if profile.see_phones
                         else 'Mobile numbers are now hidden for you (98••• ••403).')
    back = request.POST.get('next', '')
    return redirect(back if back.startswith('/') and not back.startswith('//') else 'erp:rights')


@staff_required(full_access=True)
def rights_view(request):
    src = request.POST if request.method == 'POST' else request.GET
    departments = list(Department.objects.annotate(users=Count('profiles')))
    dept = next((d for d in departments if d.pk == _int(src.get('department'))), departments[0] if departments else None)
    users = (User.objects.filter(erp_profile__department=dept).select_related('erp_profile')
             .order_by('first_name', 'username')) if dept else User.objects.none()
    target = users.filter(pk=_int(src.get('user'))).first()
    profile = target.erp_profile if target else None
    keys = [m.key for m in access.MODULES]
    tab = src.get('tab') if src.get('tab') in keys else keys[0]
    query = {'department': dept.pk if dept else '', 'tab': tab}
    if target:
        query['user'] = target.pk
    here = f"{reverse('erp:rights')}?{urlencode(query)}"

    if request.method == 'POST' and dept is not None:
        who = (target.get_full_name() or target.username) if target else dept.name
        if profile is not None and 'reset' in request.POST:
            profile.rights = None
            profile.save(update_fields=['rights'])
            messages.success(request, f'{who} now uses the {dept.name} department rights.')
            return redirect(here)
        raw = {}
        for value in request.POST.getlist('r'):
            key, _, action = value.partition(':')
            raw.setdefault(key, []).append(action)
        rights = access.clean_rights(raw) or EMPTY
        if profile is not None:
            profile.rights = rights
            profile.save(update_fields=['rights'])
        else:
            dept.rights = rights
            dept.save(update_fields=['rights'])
        messages.success(request, f'Rights saved for {who}: {access.count_enabled(rights)}'
                                  f'/{access.TOTAL_ACTIONS} enabled.')
        return redirect(here)

    if profile is not None:
        current = base_rights(profile)
    elif dept is not None:
        current = dept.rights or access.default_rights()
    else:
        current = {}
    modules = _modules(access.clean_rights(current))
    on = sum(m['on'] for m in modules)
    full_users = [u for u in User.objects.filter(is_active=True).select_related('erp_profile').order_by('first_name', 'username')
                  if erp_permission(u) == UserProfile.FULL]
    return render(request, 'erp/master/rights.html', {
        'full_users': full_users,
        'my_phones': getattr(getattr(request.user, 'erp_profile', None), 'see_phones', False),
        'departments': departments, 'dept': dept, 'users': users, 'target': target, 'tab': tab,
        'own_rights': profile is not None and profile.rights is not None,
        'target_full': target is not None and erp_permission(target) == UserProfile.FULL,
        'dept_not_set': dept is not None and not dept.rights,
        'modules': modules, 'cards': _cards(access.clean_rights(current)),
        'screens_on': sum(1 for v in access.clean_rights(current).values() if v), 'screens_total': len(access.PAGES),
        'actions': [{'key': a, 'label': access.ACTION_LABELS[a]} for a in ACTIONS],
        'total_on': on, 'total': access.TOTAL_ACTIONS,
        'total_pct': round(on * 100 / access.TOTAL_ACTIONS) if access.TOTAL_ACTIONS else 0,
        'user_count': users.count(),
    })
