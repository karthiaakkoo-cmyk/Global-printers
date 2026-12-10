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
    'designer': ('designing',), 'printing': ('ready', 'printing'), 'cutting': ('printed', 'cutting'),
    'binding': ('cut', 'binding'), 'packing': ('finished', 'packing'), 'delivery': ('packed',),
}


def _dept_counts():
    from django.db.models import Count
    from .models import JobCard
    by_stage = dict(JobCard.objects.values_list('stage').annotate(n=Count('id')))
    counts = {dept: sum(by_stage.get(s, 0) for s in stages) for dept, stages in DEPT_STAGES.items()}
    counts['inward'] = by_stage.get(JobCard.INWARD, 0) + by_stage.get(JobCard.ISSUE, 0)   # Inward page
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
