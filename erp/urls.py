"""ERP routes, all under /erp/ (see config/urls.py). Grouped like the menu."""
from django.urls import path

from .views import (accounts, costing, dashboard, departments, flow, jobs, leads, lists, master, outsource, print_desk,
                    production, purchase, rights, stock, desks)

app_name = 'erp'

urlpatterns = [
    # Dashboard
    path('', dashboard.dashboard, name='dashboard'),

    # Print Costing
    path('costing/', costing.costing, name='costing'),

    # Job Orders
    path('jobs/', jobs.job_list, name='job_list'),
    path('jobs/new/', jobs.job_create, name='job_create'),
    path('jobs/<int:pk>/', jobs.job_detail, name='job_detail'),
    path('jobs/<int:pk>/edit/', jobs.job_edit, name='job_edit'),
    path('jobs/<int:pk>/delete/', jobs.job_delete, name='job_delete'),
    path('jobs/<int:pk>/status/', jobs.job_status, name='job_status'),

    # Production: Job Card & Delivery Kit
    path('production/', production.production_dashboard, name='production_dashboard'),
    path('production/cards/', production.jobcard_list, name='jobcard_list'),
    path('production/cards/new/', production.jobcard_create, name='jobcard_create'),
    path('production/cards/customer/<int:pk>/jobs/', production.jobcard_customer_jobs, name='jobcard_customer_jobs'),
    path('production/cards/<int:pk>/', production.jobcard_detail, name='jobcard_detail'),
    path('production/cards/<int:pk>/edit/', production.jobcard_edit, name='jobcard_edit'),
    path('production/cards/<int:pk>/delete/', production.jobcard_delete, name='jobcard_delete'),
    path('production/cards/<int:pk>/status/', production.jobcard_status, name='jobcard_status'),
    path('production/cards/<int:pk>/send-to-printing/', production.jobcard_send_printing,
         name='jobcard_send_printing'),
    path('production/cards/<int:pk>/print/', production.jobcard_print, name='jobcard_print'),
    path('production/cards/<int:pk>/material/<int:mid>/', production.jobcard_material, name='jobcard_material'),
    path('production/machines/', production.machine_board, name='machine_board'),
    path('production/designer/', desks.designer_desk, name='designer_desk'),
    path('production/designer/<int:pk>/', desks.designer_action, name='designer_action'),
    path('production/printing/', desks.printing_desk, name='printing_desk'),
    path('production/printing/<int:pk>/', desks.printing_action, name='printing_action'),
    path('production/cutting/', desks.cutting_desk, name='cutting_desk'),
    path('production/cutting/<int:pk>/', desks.cutting_action, name='cutting_action'),
    path('production/binding/', desks.binding_desk, name='binding_desk'),
    path('production/binding/<int:pk>/', desks.binding_action, name='binding_action'),
    path('production/packing/', desks.packing_desk, name='packing_desk'),
    path('production/packing/<int:pk>/', desks.packing_action, name='packing_action'),
    path('production/delivery/', desks.delivery_desk, name='delivery_desk'),
    path('production/delivery/<int:pk>/', desks.delivery_action, name='delivery_action'),
    path('production/delivery/<int:pk>/challan/', desks.delivery_challan, name='delivery_challan'),
    path('production/inward/', flow.inward_list, name='inward_list'),
    path('production/inward/new/', flow.inward_create, name='inward_create'),
    path('production/inward/<int:pk>/edit/', flow.inward_edit, name='inward_edit'),
    path('production/inward/<int:pk>/delete/', flow.inward_delete, name='inward_delete'),
    path('production/inward/<int:pk>/approve/', flow.inward_approve, name='inward_approve'),
    path('production/inward/card/<int:pk>/approve/', flow.card_material_approve, name='card_material_approve'),
    path('production/material-issue/', flow.issue_desk, name='issue_desk'),
    path('production/material-issue/new/', flow.material_issue_create, name='material_issue_create'),
    path('production/material-issue/<int:pk>/delete/', flow.material_issue_delete, name='material_issue_delete'),
    path('production/requirements/', flow.requirement_list, name='requirement_list'),
    path('production/requirements/<int:pk>/', flow.requirement_entry, name='requirement_entry'),
    path('production/to-bill/', flow.bill_desk, name='bill_desk'),
    path('production/to-bill/<int:pk>/', flow.bill_action, name='bill_action'),
    path('production/outsource/', outsource.outsource_list, name='outsource_list'),
    path('production/outsource/new/', outsource.outsource_create, name='outsource_create'),
    path('production/outsource/<int:pk>/edit/', outsource.outsource_edit, name='outsource_edit'),
    path('production/outsource/<int:pk>/delete/', outsource.outsource_delete, name='outsource_delete'),
    path('production/outsource/<int:pk>/status/', outsource.outsource_status, name='outsource_status'),

    # Stock: Paper & Ink Stock Kit
    path('stock/', stock.stock_dashboard, name='stock_dashboard'),
    path('stock/movements/', stock.movement_list, name='stock_movement_list'),
    path('stock/movements/new/', stock.movement_create, name='stock_movement_create'),
    path('stock/movements/<int:pk>/edit/', stock.movement_edit, name='stock_movement_edit'),
    path('stock/movements/<int:pk>/delete/', stock.movement_delete, name='stock_movement_delete'),
    path('stock/reorder/', stock.stock_reorder, name='stock_reorder'),
    path('stock/consumption/', stock.consumption_list, name='consumption_list'),
    path('stock/consumption/new/', stock.consumption_create, name='consumption_create'),
    path('stock/ledger/', stock.stock_ledger, name='stock_ledger'),

    # Leads & Repeat Customer Kit
    path('leads/', leads.lead_list, name='lead_list'),
    path('leads/new/', leads.lead_create, name='lead_create'),
    path('leads/<int:pk>/', leads.lead_detail, name='lead_detail'),
    path('leads/<int:pk>/edit/', leads.lead_edit, name='lead_edit'),
    path('leads/<int:pk>/delete/', leads.lead_delete, name='lead_delete'),
    path('leads/<int:pk>/stage/', leads.lead_stage, name='lead_stage'),
    path('leads/<int:pk>/job/', leads.lead_to_job, name='lead_to_job'),
    path('leads/sources/', leads.source_board, name='lead_source_board'),
    path('leads/dashboard/', leads.leads_dashboard, name='leads_dashboard'),

    # Purchase & Supplier Ledger Kit
    path('purchases/', purchase.purchase_list, name='purchase_list'),
    path('purchases/new/', purchase.purchase_create, name='purchase_create'),
    path('purchases/<int:pk>/edit/', purchase.purchase_edit, name='purchase_edit'),
    path('purchases/<int:pk>/delete/', purchase.purchase_delete, name='purchase_delete'),
    path('purchases/<int:pk>/pay/', purchase.purchase_pay, name='purchase_pay'),
    path('purchases/suppliers/', purchase.supplier_ledger, name='supplier_ledger'),
    path('purchases/dashboard/', purchase.purchase_dashboard, name='purchase_dashboard'),
    path('purchases/orders/', purchase.po_list, name='po_list'),
    path('purchases/orders/new/', purchase.po_create, name='po_create'),
    path('purchases/orders/<int:pk>/edit/', purchase.po_edit, name='po_edit'),
    path('purchases/orders/<int:pk>/delete/', purchase.po_delete, name='po_delete'),
    path('purchases/orders/<int:pk>/status/', purchase.po_status, name='po_status'),

    # Accounts
    path('payments/', accounts.payment_list, name='payment_list'),
    path('payments/new/', accounts.payment_create, name='payment_create'),
    path('payments/<int:pk>/edit/', accounts.payment_edit, name='payment_edit'),
    path('payments/<int:pk>/delete/', accounts.payment_delete, name='payment_delete'),
    path('dues/', accounts.dues, name='dues'),

    # Print Desk
    path('print/', print_desk.print_desk, name='print_desk'),
    path('print/<int:pk>/<str:doc>/', print_desk.print_doc, name='print_doc'),

    # Master Data: customers, settings, users
    path('customers/', master.customer_list, name='customer_list'),
    path('customers/new/', master.customer_create, name='customer_create'),
    path('customers/<int:pk>/', master.customer_edit, name='customer_edit'),
    path('customers/<int:pk>/delete/', master.customer_delete, name='customer_delete'),
    path('customers/<int:pk>/active/', master.customer_active, name='customer_active'),
    path('customers/<int:pk>/view/', master.customer_detail, name='customer_detail'),
    path('settings/', master.settings_view, name='settings'),
    path('users/', master.user_list, name='user_list'),
    path('users/new/', master.user_create, name='user_create'),
    path('users/<int:pk>/edit/', master.user_edit, name='user_edit'),
    path('rights/', rights.rights_view, name='rights'),
    path('rights/my-phones/', rights.my_phones, name='my_phones'),

    # Master Data lists: machines, operators, stock items, places, lead sources, products, team,
    # suppliers, items you buy, extra components (see LISTS in views/lists.py)
    path('master/departments/<int:pk>/sections/add/', departments.section_add, name='section_add'),
    path('master/sections/<int:pk>/edit/', departments.section_edit, name='section_edit'),
    path('master/sections/<int:pk>/delete/', departments.section_delete, name='section_delete'),
    path('master/<slug:kind>/', lists.master_list, name='master_list'),
    path('master/<slug:kind>/new/', lists.master_create, name='master_create'),
    path('master/<slug:kind>/quick-add/', lists.master_quick_add, name='master_quick_add'),
    path('master/<slug:kind>/<int:pk>/edit/', lists.master_edit, name='master_edit'),
    path('master/<slug:kind>/<int:pk>/delete/', lists.master_delete, name='master_delete'),
    path('master/<slug:kind>/<int:pk>/status/', lists.master_status, name='master_status'),
    path('master/<slug:kind>/<int:pk>/active/', lists.master_active, name='master_active'),
]
