from django.contrib import admin

from .models import (BusinessSettings, CostComponent, Customer, JobCard, JobOrder, Machine, Operator, Payment,
                     Lead, LeadProduct, LeadSource, StockItem, StockMovement, StockPlace, TeamMember)


@admin.register(Customer)
class CustomerAdmin(admin.ModelAdmin):
    list_display = ['name', 'city', 'phone', 'gstin']
    search_fields = ['name', 'city__name', 'phone', 'gstin']


class PaymentInline(admin.TabularInline):
    model = Payment
    extra = 0


@admin.register(JobOrder)
class JobOrderAdmin(admin.ModelAdmin):
    list_display = ['job_no', 'date', 'customer', 'job', 'quantity', 'rate', 'status']
    list_filter = ['status']
    search_fields = ['job_no', 'job', 'customer__name']
    inlines = [PaymentInline]


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ['date', 'job', 'amount', 'mode', 'note']
    list_filter = ['mode']


@admin.register(JobCard)
class JobCardAdmin(admin.ModelAdmin):
    list_display = ['card_no', 'date', 'customer', 'job', 'machine', 'operator', 'planned_qty', 'good_qty',
                    'waste_qty', 'hours', 'status']
    list_filter = ['status', 'machine', 'operator']
    search_fields = ['card_no', 'job', 'customer__name']


@admin.register(StockItem)
class StockItemAdmin(admin.ModelAdmin):
    list_display = ['code', 'description', 'unit', 'opening_stock', 'reorder_level', 'rate', 'is_active']
    search_fields = ['code', 'description']


@admin.register(StockMovement)
class StockMovementAdmin(admin.ModelAdmin):
    list_display = ['date', 'movement', 'item', 'qty', 'place', 'party', 'ref']
    list_filter = ['movement', 'place']
    search_fields = ['item__code', 'item__description', 'party', 'ref']


@admin.register(Lead)
class LeadAdmin(admin.ModelAdmin):
    list_display = ['date', 'name', 'phone', 'city', 'source', 'wants', 'expected_value', 'stage', 'handled_by',
                    'next_follow_up']
    list_filter = ['stage', 'source', 'handled_by']
    search_fields = ['name', 'phone', 'city__name']


admin.site.register(BusinessSettings)
admin.site.register(CostComponent)
admin.site.register(Machine)
admin.site.register(Operator)
admin.site.register(StockPlace)
admin.site.register(LeadSource)
admin.site.register(LeadProduct)
admin.site.register(TeamMember)
