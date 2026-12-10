"""Master Data -> Departments: the list with each department's sections (pop-up to add / rename / delete).
Create / edit / delete of a department itself use the shared Master Data pages (views/lists.py)."""
from django.db.models import Count, Prefetch, Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, render
from django.utils import timezone

from ..models import Department, Section
from .common import _page, staff_required

# Icon + colour for the department tile: first keyword found in the name wins
ICONS = [(('account', 'finance'), 'wallet'), (('sales', 'crm', 'market', 'brand'), 'trend'),
         (('print', 'press', 'production', 'machine', 'plant'), 'printer'), (('design', 'pre-press', 'prepress'), 'file'),
         (('store', 'stock', 'supply', 'dispatch'), 'box'), (('purchase', 'buy'), 'cart'),
         (('it', 'admin', 'system'), 'database'), (('service', 'maintenance', 'repair'), 'gear'),
         (('hr', 'people', 'staff'), 'customers')]
COLOURS = ['#4f63e7', '#22a06b', '#8b5cf6', '#0f9d9a', '#f08c1a', '#5b6575', '#1aa3c4', '#e64980', '#f76707', '#12b886']


def _icon(name):
    words = name.lower().replace('&', ' ').replace('-', ' ').split()
    for keys, icon in ICONS:
        if any(k in words or (len(k) > 3 and k in name.lower()) for k in keys):
            return icon
    return 'customers'


def _when(value):
    return timezone.localtime(value).strftime('%d/%m/%Y, %H:%M') if value else ''


def _who(user):
    if not user:
        return None
    name = user.get_full_name() or user.username
    return {'name': name.upper(), 'initials': ''.join(p[0] for p in name.split()[:2]).upper() or '?'}


def section_row(s):
    return {'id': s.id, 'name': s.name, 'created_at': _when(s.created_at), 'created_by': _who(s.created_by),
            'updated_at': _when(s.updated_at), 'updated_by': _who(s.updated_by)}


def department_list(request, m):
    q = request.GET.get('q', '').strip()
    sections = Section.objects.select_related('created_by', 'updated_by')
    qs = (Department.objects.select_related('created_by', 'updated_by')
          .prefetch_related(Prefetch('sections', queryset=sections))
          .annotate(users=Count('profiles', distinct=True), n_sections=Count('sections', distinct=True))
          .order_by('order', 'id'))
    if q:
        qs = qs.filter(Q(name__icontains=q) | Q(sections__name__icontains=q)).distinct()
    page = _page(request, qs)

    every = list(Department.objects.annotate(n=Count('sections')).values_list('name', 'n'))
    largest = max(every, key=lambda x: x[1], default=None)
    rows, data = [], {}
    for d in page:
        rows.append({'d': d, 'icon': _icon(d.name), 'colour': COLOURS[d.pk % len(COLOURS)],
                     'created_by': _who(d.created_by), 'updated_by': _who(d.updated_by)})
        data[d.pk] = {'name': d.name, 'sections': [section_row(s) for s in d.sections.all()]}
    return render(request, 'erp/master/department_list.html', {
        'm': m, 'page': page, 'rows': rows, 'sections_data': data, 'q': q,
        'kpi': {'departments': len(every), 'sections': sum(n for _, n in every),
                'empty': sum(1 for _, n in every if not n),
                'largest': largest if largest and largest[1] else None},
    })


def _name(request):
    return ' '.join(request.POST.get('name', '').split())


def _clash(department, name, exclude=None):
    qs = department.sections.filter(name__iexact=name)
    if exclude:
        qs = qs.exclude(pk=exclude.pk)
    return qs.exists()


@staff_required(full_access=True)
def section_add(request, pk):
    """The pop-up's "+ Add Section" (POST name, JSON answer)."""
    department = get_object_or_404(Department, pk=pk)
    if request.method != 'POST':
        return JsonResponse({'ok': False, 'error': 'POST only.'}, status=405)
    name = _name(request)
    if not name:
        return JsonResponse({'ok': False, 'error': 'Type the section name.'}, status=400)
    if _clash(department, name):
        return JsonResponse({'ok': False, 'error': f'{name} is already in {department.name}.'}, status=400)
    order = (department.sections.order_by('-order').values_list('order', flat=True).first() or 0) + 1
    s = Section.objects.create(department=department, name=name[:80], order=order,
                               created_by=request.user, updated_by=request.user)
    return JsonResponse({'ok': True, 'section': section_row(s)})


@staff_required(full_access=True)
def section_edit(request, pk):
    """Rename a section from the pop-up (POST name, JSON answer)."""
    s = get_object_or_404(Section.objects.select_related('department', 'created_by'), pk=pk)
    if request.method != 'POST':
        return JsonResponse({'ok': False, 'error': 'POST only.'}, status=405)
    name = _name(request)
    if not name:
        return JsonResponse({'ok': False, 'error': 'Type the section name.'}, status=400)
    if _clash(s.department, name, exclude=s):
        return JsonResponse({'ok': False, 'error': f'{name} is already in {s.department.name}.'}, status=400)
    s.name, s.updated_by = name[:80], request.user
    s.save()
    return JsonResponse({'ok': True, 'section': section_row(s)})


@staff_required(full_access=True)
def section_delete(request, pk):
    s = get_object_or_404(Section, pk=pk)
    if request.method != 'POST':
        return JsonResponse({'ok': False, 'error': 'POST only.'}, status=405)
    s.delete()
    return JsonResponse({'ok': True})
