"""Values the top header needs on every ERP page (avatar, role, quote bell)."""
from . import rights as access
from .phones import phones_visible
from .models import BusinessSettings, JobOrder, UserProfile, erp_permission, user_rights


def erp_header(request):
    user = getattr(request, 'user', None)
    permission = erp_permission(user) if user else None
    if not permission:
        return {}

    name = user.get_full_name() or user.first_name or user.username
    profile = getattr(user, 'erp_profile', None)
    if profile and profile.role:
        role = profile.role
    elif user.is_superuser:
        role = 'Administrator'
    else:
        role = dict(UserProfile.PERMISSION_CHOICES).get(permission, '').split(' (')[0]

    initials = ''.join(part[0] for part in name.split()[:2]).upper() or '?'
    return {
        'header_name': name,
        'header_role': role,
        'header_initials': initials,
        'header_quotes': JobOrder.objects.filter(status=JobOrder.QUOTE).count(),
        'header_full_access': permission == UserProfile.FULL,
        'header_logo': BusinessSettings.load().logo_url,   # Settings -> Logo, or the built-in one
        'show_phones': phones_visible(user),                 # call / WhatsApp links only when numbers are shown
        # Department rights per module: header_rights.jobs == 'none' hides that menu
        'header_rights': _menu_rights(user),
        # Department bar under the menu: Designer, Printing ... Delivery with their waiting + running cards
        'dept_counts': _dept_counts(),
    }


DEPT_STAGES = {
    'designer': ('designing',), 'printing': ('ready', 'printing'), 'cutting': ('precut', 'precutting', 'printed', 'cutting', 'diecut', 'diecutting'),
    'binding': ('cut', 'binding'), 'making': ('make', 'making'), 'packing': ('finished', 'packing'), 'delivery': ('packed',),
}


def _dept_counts():
    from django.db.models import Count
    from .models import JobCard
    by_stage = dict(JobCard.objects.values_list('stage').annotate(n=Count('id')))
    counts = {dept: sum(by_stage.get(s, 0) for s in stages) for dept, stages in DEPT_STAGES.items()}
    from .models import InwardMapping
    counts['inward_pending'] = InwardMapping.objects.filter(approved_at__isnull=True).count()   # to approve
    counts['inward'] = by_stage.get(JobCard.INWARD, 0)                                      # waiting for material
    counts['approve'] = counts['inward_pending']                 # Without material: inward to approve
    counts['issue'] = JobCard.objects.filter(stage=JobCard.INWARD, processing_type=JobCard.WITH_MATERIAL).count()
    counts['bill'] = JobCard.objects.filter(stage=JobCard.DELIVERED, billed_at__isnull=True).count()
    return counts


def _menu_rights(user):
    """'edit' / 'none' per page key and per module key: header_rights.stock == 'none' hides the Stock menu."""
    rights = user_rights(user)
    menu = {}
    for module in access.MODULES:
        any_page = False
        for page in module.pages:
            if page.key == 'see_phones':   # a permission, not a page in the menu
                continue
            ok = rights is None or access.VIEW in rights.get(page.key, ())
            menu[page.key] = 'edit' if ok else 'none'
            any_page = any_page or ok
        menu[module.key] = 'edit' if any_page else 'none'
    lists = [k for k in menu if k.startswith('m_') and k != 'm_departments']
    menu['master_lists'] = 'edit' if any(menu[k] == 'edit' for k in lists) else 'none'
    return menu


# ---------------------------------------------------------------- breadcrumbs
# Dashboard > menu group > parent list. The page's own heading is the last crumb (filled in base.html).
_GROUPS = [
    # (menu label, link url name, url names in the group: exact names or 'prefix*')
    ('Dashboard', 'dashboard', ('production_dashboard', 'stock_dashboard', 'leads_dashboard', 'purchase_dashboard')),
    ('Master Data', 'customer_list', ('customer_*', 'user_*', 'rights', 'my_phones', 'settings', 'section_*', 'master_*',
                                                'jc_layout')),
    ('Job Card', 'jobcard_list', ('job_*', 'jobcard_*', 'machine_board', 'cover_stock*', 'outsource_*', 'costing',
                                  'print_desk', 'print_doc')),
    ('Production', 'production_dashboard', ('designer_*', 'printing_*', 'cutting_*', 'binding_*', 'making_*',
                                            'packing_*', 'delivery_*')),
    ('Leads', 'lead_list', ('lead_*',)),
    ('Consumable', 'purchase_list', ('stock_*', 'consumption_*', 'purchase_*', 'supplier_ledger', 'po_*', 'inward_*',
                                     'mapping_*', 'card_material_*', 'issue_desk', 'material_*', 'requirement_*', 'bill_*')),
    ('Accounts', 'payment_list', ('payment_*', 'dues')),
]

# Lists that a create / edit / detail page belongs under.
_LISTS = {
    'job': ('job_list', 'Quotations'), 'jobcard': ('jobcard_list', 'Job Cards'),
    'customer': ('customer_list', 'Customers'), 'user': ('user_list', 'Users'),
    'lead': ('lead_list', 'Leads'), 'purchase': ('purchase_list', 'Purchase bills'),
    'po': ('po_list', 'Purchase orders'), 'payment': ('payment_list', 'Payments'),
    'stock_movement': ('stock_movement_list', 'Stock movements'), 'consumption': ('consumption_list', 'Consumption'),
    'outsource': ('outsource_list', 'Outsource'), 'inward': ('inward_list', 'Inward'),
    'requirement': ('requirement_list', 'Requirements'), 'cover_stock': ('cover_stock', 'Cover stock'),
    'material_issue': ('material_issues', 'Material issues'),
}
_PARENT = {   # pages whose parent is not "<name>_list"
    'inward_mapped_list': ('inward_mapping', 'Inward mapping'),
    'print_doc': ('print_desk', 'Print desk'),
    'delivery_challan': ('delivery_desk', 'Delivery'),
}
_PAGE_SUFFIXES = ('_create', '_edit', '_detail', '_entry', '_size', '_print', '_material', '_customer_jobs')


def _match(name, patterns):
    return any(name.startswith(p[:-1]) if p.endswith('*') else name == p for p in patterns)


def erp_breadcrumbs(request):
    from django.urls import NoReverseMatch, reverse

    match = getattr(request, 'resolver_match', None)
    if not match or match.namespace != 'erp' or match.url_name == 'dashboard':
        return {}
    name, crumbs = match.url_name, [('Dashboard', reverse('erp:dashboard'))]

    def add(label, url_name, **kwargs):
        try:
            url = reverse('erp:' + url_name, kwargs=kwargs or None)
        except NoReverseMatch:
            return
        if url != request.path and all(url != u for _, u in crumbs):
            crumbs.append((label, url))

    for label, link, patterns in _GROUPS:
        if _match(name, patterns):
            if link != 'dashboard':
                add(label, link)
            break

    if name.startswith('master_') or name.startswith('section_'):
        from .views.lists import BY_SLUG
        kind = match.kwargs.get('kind', 'departments')
        if kind in BY_SLUG:
            add(BY_SLUG[kind].title, 'master_list', kind=kind)
    elif name in _PARENT:
        add(_PARENT[name][1], _PARENT[name][0])
    else:
        for suffix in _PAGE_SUFFIXES:
            if name.endswith(suffix) and name[:-len(suffix)] in _LISTS:
                link, label = _LISTS[name[:-len(suffix)]]
                add(label, link)
                break
    return {'breadcrumbs': crumbs}
