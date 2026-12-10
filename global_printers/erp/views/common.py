"""Shared by every screen: access rules, sign-up, paging and the "Are you sure?" delete page.
Every view needs a logged-in STAFF user (tick "Staff status" for an employee in /admin/).
"""
from functools import wraps

from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.views import redirect_to_login
from django.core.paginator import Paginator
from django.db.models import ProtectedError
from django.shortcuts import redirect, render

from django.http import JsonResponse

from .. import rights as access
from ..models import UserProfile, erp_permission, user_rights


PAGE_SIZE = 15                    # rows per page when nothing is picked in "View"

def _denied(request, reason):
    if 'application/json' in request.headers.get('Accept', ''):
        return JsonResponse({'ok': False, 'error': reason}, status=403)
    return render(request, 'erp/auth/no_permission.html', {'reason': reason}, status=403)


def staff_required(view=None, *, full_access=False):
    """
    Access rules for every ERP screen:
      - logged out            -> login page
      - no ERP access         -> "waiting for access" page
      - View only permission  -> can open pages but cannot save anything (POST)
      - full_access=True      -> only "Full access" users (Users, Settings)
      - department rights     -> each page needs its action (view / create / update / delete / status),
                                 see erp/rights.py and the Department Rights screen
    """
    def decorator(view_func):
        @wraps(view_func)
        def wrapper(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect_to_login(request.get_full_path())
            permission = erp_permission(request.user)
            if permission is None:
                return render(request, 'erp/auth/pending.html', status=403)
            request.erp_permission = permission
            match = getattr(request, 'resolver_match', None)
            page, action = access.resolve(match.url_name, match.kwargs, request.method) if match else (None, None)
            rights = user_rights(request.user)
            if page is not None and rights is not None:
                allowed = rights.get(page.key, set())
                if action not in allowed:
                    reason = (f'You do not have {access.ACTION_LABELS[action]} rights for {page.label}. '
                              'Ask the owner to change your department rights.')
                    return _denied(request, reason)
                if not allowed & {access.CREATE, access.UPDATE, access.DELETE, access.STATUS}:
                    permission = request.erp_permission = UserProfile.VIEW  # pages hide add / edit buttons too
            elif full_access and permission != UserProfile.FULL:
                return _denied(request, 'Only users with Full access can open this page.')
            if request.method == 'POST' and permission == UserProfile.VIEW:
                return render(request, 'erp/auth/no_permission.html',
                              {'reason': 'Your account is View only. Ask the owner to change your permission.'},
                              status=403)
            return view_func(request, *args, **kwargs)
        return wrapper
    return decorator(view) if view else decorator


def register(request):
    """
    Sign-up page. New users are NOT staff: they see "waiting for access"
    until the owner ticks "Staff status" for them in /admin/.
    """
    if request.user.is_authenticated:
        return redirect('erp:dashboard')
    form = UserCreationForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        login(request, form.save())
        return redirect('erp:dashboard')
    return render(request, 'erp/auth/register.html', {'form': form})


PAGE_SIZES = (10, 15, 25, 50, 100)  # "View N rows" under every list; "all" shows everything
ALL_ROWS = 5000                  # top limit for "All" (and for Export)


def _page(request, queryset):
    """One page of a list, with what the list footer (partials/pagination.html) needs:
    rows per page (?per_page=25 / all), page links with … gaps, and the filters to keep."""
    wanted = request.GET.get('per_page', '')
    if wanted == 'all':
        size = ALL_ROWS
    elif wanted.isdigit() and int(wanted) in PAGE_SIZES:
        size = int(wanted)
    else:
        wanted, size = str(PAGE_SIZE), PAGE_SIZE
    paginator = Paginator(queryset, size)
    page = paginator.get_page(request.GET.get('page'))
    page.per_page = wanted
    page.page_sizes = PAGE_SIZES
    page.links = list(paginator.get_elided_page_range(page.number, on_each_side=1, on_ends=1))
    params = request.GET.copy()
    params.pop('page', None)
    page.base_qs = params.urlencode()          # filters + per_page, for the page links
    params.pop('per_page', None)
    page.filter_fields = [(k, v) for k in params for v in params.getlist(k)]   # hidden inputs of "View"
    return page


def _confirm_delete(request, obj, label, back_url, list_url):
    """Shared 'Are you sure?' page for deletes (POST only does the delete)."""
    if request.method == 'POST':
        try:
            obj.delete()
            messages.success(request, f'{label} deleted.')
            return redirect(list_url)
        except ProtectedError:
            messages.error(request, f'{label} cannot be deleted because other records use it '
                                    '(jobs or payments). Delete those first.')
            return redirect(back_url)
    return render(request, 'erp/partials/confirm_delete.html', {'label': label, 'back_url': back_url})
