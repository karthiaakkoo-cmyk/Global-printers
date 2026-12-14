"""Department rights: every ERP page, grouped like the Department Rights screen
(module -> group -> page -> actions), and the rules that decide what a user may do.

Rights are stored as {page_key: [actions]} on a Department (for all its users) or on one
UserProfile (that user only, overrides the department). Users with Full access can do everything.
Nothing here imports models, so models can use it.
"""
from dataclasses import dataclass, field

VIEW, CREATE, UPDATE, DELETE, STATUS = 'view', 'create', 'update', 'delete', 'status'
ACTION_LABELS = {VIEW: 'View', CREATE: 'Create', UPDATE: 'Update', DELETE: 'Delete', STATUS: 'Status'}
CRUD = (VIEW, CREATE, UPDATE, DELETE)
CRUDS = CRUD + (STATUS,)


@dataclass
class Page:
    key: str
    label: str
    actions: tuple
    urls: dict = field(default_factory=dict)   # url name -> action it needs
    admin: bool = False                        # Master Data page: off unless rights give it
    default: tuple = None                      # actions a user has before any rights are set

    def __post_init__(self):
        if self.default is None:
            self.default = () if self.admin else self.actions


@dataclass
class Group:
    key: str
    label: str
    pages: list


@dataclass
class Module:
    key: str
    label: str
    icon: str
    groups: list

    @property
    def pages(self):
        return [p for g in self.groups for p in g.pages]


def _crud_urls(prefix, list_name=None, status=None, extra=None):
    urls = {list_name or f'{prefix}_list': VIEW, f'{prefix}_create': CREATE, f'{prefix}_edit': UPDATE,
            f'{prefix}_delete': DELETE}
    if status:
        urls[status] = STATUS
    urls.update(extra or {})
    return urls


def master_key(slug):
    """Page key of a Master Data list: 'stock-items' -> 'm_stock_items'."""
    return 'm_' + slug.replace('-', '_')


def _list(slug, label, default=None):
    """One Master Data list (machines, suppliers ...). Its URLs are master_* with kind=<slug>."""
    return Page(master_key(slug), label, CRUD, admin=True, default=default)


DASH = (VIEW,)
MODULES = [
    Module('dashboard', 'Dashboard', 'dashboard', [
        Group('dashboards', 'Dashboards', [
            Page('dashboard', 'Main dashboard', DASH, {'dashboard': VIEW}),
            Page('production_dashboard', 'Production dashboard', DASH, {'production_dashboard': VIEW}),
            Page('stock_dashboard', 'Stock dashboard', DASH, {'stock_dashboard': VIEW}),
            Page('leads_dashboard', 'Leads dashboard', DASH, {'leads_dashboard': VIEW}),
            Page('purchase_dashboard', 'Purchase dashboard', DASH, {'purchase_dashboard': VIEW}),
        ]),
    ]),
    Module('master', 'Master Creation', 'database', [
        Group('people', 'People and access', [
            Page('users', 'User creation', (VIEW, CREATE, UPDATE),
                 {'user_list': VIEW, 'user_create': CREATE, 'user_edit': UPDATE}, admin=True),
            _list('departments', 'Department creation'),
            Page('rights', 'Department rights', (VIEW, UPDATE), {'rights': UPDATE}, admin=True),
        ]),
        Group('parties', 'Parties', [
            Page('customers', 'Customers', CRUD, _crud_urls('customer', extra={'customer_active': UPDATE,
                                                                               'customer_detail': VIEW})),
            _list('suppliers', 'Vendors'),
        ]),
        Group('items', 'Items and consumables', [
            _list('items', 'Items (what you sell)'),
            _list('product-sections', 'Item sections', default=(CREATE,)),
            _list('product-categories', 'Item categories', default=(CREATE,)),
            _list('product-sub-categories', 'Item sub-categories', default=(CREATE,)),
            _list('finishes', 'Finishing types', default=(CREATE,)),
            _list('product-types', 'Product types'),
            Page('jc_layout', 'Job card layout', (VIEW, UPDATE), {'jc_layout': UPDATE}, admin=True),
            _list('paper-types', 'Paper types'),
            _list('cover-sizes', 'Cover sizes'),
            _list('cover-papers', 'Cover papers', default=(CREATE,)),
            _list('cover-routes', 'Work order routes'),
            _list('cut-sizes', 'Cutting sizes'),
            _list('stock-items', 'Consumables (what you buy)'),
            _list('item-sections', 'Consumable sections', default=(CREATE,)),
            _list('item-categories', 'Consumable categories', default=(CREATE,)),
            _list('item-sub-categories', 'Consumable sub-categories', default=(CREATE,)),
            _list('stock-places', 'Stock places'),
        ]),
        Group('production_lists', 'Production', [
            _list('machines', 'Machines'),
            _list('machine-types', 'Machine types', default=(CREATE,)),
            _list('outsource-types', 'Outsource work types', default=(CREATE,)),
            _list('operators', 'Operators'),
            _list('operator-types', 'Operator types', default=(CREATE,)),
            _list('job-types', 'Job types'),
            _list('extra-components', 'Extra components'),
        ]),
        Group('lead_lists', 'Leads', [
            _list('lead-sources', 'Lead sources', default=(CREATE,)),
            _list('lead-products', 'Lead products'),
            _list('team', 'Team'),
            _list('positions', 'Positions', default=(CREATE,)),
            _list('business-categories', 'Business categories', default=(CREATE,)),
            _list('industry-sectors', 'Industry sectors', default=(CREATE,)),
            _list('countries', 'Countries', default=(CREATE,)),
            _list('states', 'States', default=(CREATE,)),
            _list('districts', 'Districts', default=(CREATE,)),
            _list('cities', 'Cities', default=(CREATE,)),
            _list('regions', 'Regions', default=(CREATE,)),
        ]),
        Group('settings', 'Settings', [
            Page('settings', 'Business & rates', (VIEW, UPDATE), {'settings': UPDATE}, admin=True),
        ]),
    ]),
    Module('jobs', 'Quotations', 'orders', [
        Group('job_orders', 'Quotations', [
            Page('job_orders', 'Quotations', CRUDS, _crud_urls('job', status='job_status', extra={'job_detail': VIEW})),
        ]),
        Group('costing', 'Costing and printing', [
            Page('costing', 'Print costing', (VIEW,), {'costing': VIEW}),
            Page('print', 'Print desk', (VIEW,), {'print_desk': VIEW, 'print_doc': VIEW}),
        ]),
    ]),
    Module('production', 'Job Card', 'gear', [
        Group('cards', 'Job cards', [
            Page('job_cards', 'Job cards', CRUDS,
                 _crud_urls('jobcard', status='jobcard_status', extra={'jobcard_print': VIEW, 'jobcard_detail': VIEW,
                                                                   'jobcard_material': STATUS,
                                                                   'jobcard_send_printing': STATUS,
                                                                   'jobcard_customer_jobs': CREATE})),
            Page('machine_board', 'Machine board', (VIEW,), {'machine_board': VIEW}),
            Page('cover_stock', 'Cover stock', (VIEW, CREATE, DELETE),
                 {'cover_stock': VIEW, 'cover_stock_size': VIEW, 'cover_stock_delete': DELETE}),
        ]),
        Group('desks', 'Department screens', [
            Page('designer_desk', 'Designer screen', (VIEW, STATUS),
                 {'designer_desk': VIEW, 'designer_action': STATUS}),
            Page('printing_desk', 'Printing screen', (VIEW, STATUS),
                 {'printing_desk': VIEW, 'printing_action': STATUS}),
            Page('cutting_desk', 'Cutting screen', (VIEW, STATUS),
                 {'cutting_desk': VIEW, 'cutting_action': STATUS}),
            Page('binding_desk', 'Binding screen', (VIEW, STATUS),
                 {'binding_desk': VIEW, 'binding_action': STATUS}),
            Page('making_desk', 'Cover making screen', (VIEW, STATUS),
                 {'making_desk': VIEW, 'making_action': STATUS}),
            Page('packing_desk', 'Packing screen', (VIEW, STATUS),
                 {'packing_desk': VIEW, 'packing_action': STATUS}),
            Page('delivery_desk', 'Delivery screen', (VIEW, STATUS),
                 {'delivery_desk': VIEW, 'delivery_action': STATUS, 'delivery_challan': VIEW}),
            Page('inward', 'Customer inward', CRUDS,
                 _crud_urls('inward', extra={'material_waiting': VIEW, 'inward_mapping': CREATE,
                                             'inward_mapped_list': VIEW})),
            Page('requirements', 'Material requirement', (VIEW, UPDATE),
                 {'requirement_list': VIEW, 'requirement_entry': UPDATE}),
            Page('issue_desk', 'Material issue', (VIEW, CREATE, DELETE),
                 {'issue_desk': VIEW, 'material_issue_create': CREATE, 'material_issue_delete': DELETE,
                  'material_issues': VIEW}),
            Page('material_approval', 'Material approval', (VIEW, STATUS),
                 {'material_approval': VIEW, 'card_material_approve': STATUS, 'mapping_action': STATUS,
                  'mapping_approve_all': STATUS}),
            Page('bill_desk', 'To bill', (VIEW, STATUS), {'bill_desk': VIEW, 'bill_action': STATUS}),
        ]),
        Group('outsource', 'Outsource work', [
            Page('outsource', 'Outsource work', CRUDS, _crud_urls('outsource', status='outsource_status')),
        ]),
    ]),
    Module('stock', 'Stock', 'box', [
        Group('register', 'Stock register', [
            Page('stock_movements', 'Inward & issue', CRUD, _crud_urls('stock_movement')),
            Page('stock_reorder', 'Stock & reorder', (VIEW,), {'stock_reorder': VIEW}),
            Page('consumption', 'Consuming entry', (VIEW, CREATE),
                 {'consumption_list': VIEW, 'consumption_create': CREATE}),
            Page('stock_ledger', 'Stock ledger', (VIEW,), {'stock_ledger': VIEW}),
        ]),
    ]),
    Module('leads', 'Sales & CRM', 'phone', [
        Group('leads', 'Leads', [
            Page('leads', 'Leads', CRUDS, _crud_urls('lead', status='lead_stage', extra={'lead_to_job': STATUS,
                                                                                        'lead_detail': VIEW})),
            Page('lead_source_board', 'Source board', (VIEW,), {'lead_source_board': VIEW}),
        ]),
    ]),
    Module('purchase', 'Purchases', 'cart', [
        Group('bills', 'Purchase bills', [
            Page('purchases', 'Purchase bills', CRUDS, _crud_urls('purchase', status='purchase_pay')),
            Page('supplier_ledger', 'Supplier ledger', (VIEW,), {'supplier_ledger': VIEW}),
            Page('purchase_orders', 'Purchase orders', CRUDS, _crud_urls('po', status='po_status')),
        ]),
    ]),
    Module('accounts', 'Finance & Accounts', 'wallet', [
        Group('payments', 'Payments', [
            Page('payments', 'Payments', CRUD, _crud_urls('payment')),
            Page('dues', 'Customer dues', (VIEW,), {'dues': VIEW}),
        ]),
    ]),
    # Not pages: permissions. Tick View to allow (Full access users: tick it on the user instead). See erp/phones.py
    Module('security', 'Security', 'alert', [
        Group('privacy', 'Privacy', [
            Page('see_phones', 'See full mobile numbers (others see 98••• ••403)', (VIEW,), admin=True),
        ]),
    ]),
]

PAGES = {p.key: p for m in MODULES for p in m.pages}
URL_INDEX = {url: (p, action) for p in PAGES.values() for url, action in p.urls.items()}
MASTER_URLS = {'master_list': VIEW, 'master_create': CREATE, 'master_edit': UPDATE, 'master_delete': DELETE,
               'master_quick_add': CREATE, 'master_status': UPDATE, 'master_active': UPDATE}
TOTAL_ACTIONS = sum(len(p.actions) for p in PAGES.values())


def default_rights():
    return {p.key: list(p.default) for p in PAGES.values() if p.default}


def clean_rights(raw):
    """Keep only known pages and actions, in the screen's order."""
    rights = {}
    for key, actions in (raw or {}).items():
        page = PAGES.get(key)
        if not page or not isinstance(actions, (list, tuple)):
            continue
        kept = [a for a in page.actions if a in actions]
        if kept:
            rights[key] = kept
    return rights


def count_enabled(rights):
    return sum(len(v) for v in clean_rights(rights).values())


def resolve(url_name, kwargs, method):
    """(Page, action) a request needs, or (None, None) for pages outside the rights list."""
    if url_name in MASTER_URLS:
        page = PAGES.get(master_key(kwargs.get('kind', '')))
        action = MASTER_URLS[url_name]
    elif url_name in URL_INDEX:
        page, action = URL_INDEX[url_name]
    else:
        return None, None
    if page is None:
        return None, None
    if action == UPDATE and method == 'GET':
        action = VIEW  # opening an edit page shows the record; saving needs Update
    return page, action
