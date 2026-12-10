"""Leads & Repeat Customer Kit: sources, what they ask for, team, leads."""
import re

from django.db import models
from django.utils import timezone

from .base import ZERO, _NamedList
from .core import Customer


# --------------------------------------------------------------------------
# Leads & Repeat Customer Kit: sources, what they ask for, team, leads
# --------------------------------------------------------------------------
class LeadSource(_NamedList):
    """Where the enquiry came from: Reference, Walk-in, Phone call ..."""
    class Meta(_NamedList.Meta):
        pass


class LeadProduct(_NamedList):
    """What customers ask for: Visiting cards, Bill books ..."""
    class Meta(_NamedList.Meta):
        pass


class TeamMember(_NamedList):
    """Who handles the lead."""
    class Meta(_NamedList.Meta):
        pass


class Position(_NamedList):
    """Contact person's position: Owner, Manager, Purchase head ..."""
    class Meta(_NamedList.Meta):
        pass


class BusinessCategory(_NamedList):
    """Primary business category: Retail, Wholesale, Manufacturer ..."""
    class Meta(_NamedList.Meta):
        verbose_name_plural = 'business categories'


class IndustrySector(_NamedList):
    """Industry: Textiles, Food, Education, Hospital ..."""
    class Meta(_NamedList.Meta):
        pass


class Country(_NamedList):
    class Meta(_NamedList.Meta):
        verbose_name_plural = 'countries'


class State(_NamedList):
    class Meta(_NamedList.Meta):
        pass


class District(_NamedList):
    class Meta(_NamedList.Meta):
        pass


class City(_NamedList):
    """Towns and cities for addresses: Erode, Perundurai, Coimbatore ... (customers, vendors, leads)."""
    class Meta(_NamedList.Meta):
        verbose_name_plural = 'cities'


class Region(_NamedList):
    """Your own area split: Erode town, Perundurai, Gobi ..."""
    class Meta(_NamedList.Meta):
        pass


class Lead(models.Model):
    """One row per enquiry. Days open and Follow-up are worked out (see erp/leads.py)."""
    NEW = 'new'
    CONTACTED = 'contacted'
    NEGOTIATION = 'negotiation'
    WON = 'won'
    LOST = 'lost'
    STAGE_CHOICES = [
        (NEW, 'New'),
        (CONTACTED, 'Contacted'),
        (NEGOTIATION, 'Negotiation'),
        (WON, 'Won'),
        (LOST, 'Lost'),
    ]
    OPEN = (NEW, CONTACTED, NEGOTIATION)   # no quote at the lead stage: quotes go out after they become a customer
    CLOSED = (WON, LOST)

    date = models.DateField(default=timezone.localdate)
    name = models.CharField('Name', max_length=150)
    company = models.CharField('Company', max_length=150, blank=True)
    phone = models.CharField('Phone (no +)', max_length=30, blank=True)
    city = models.ForeignKey(City, on_delete=models.PROTECT, null=True, blank=True, related_name='leads')
    source = models.ForeignKey(LeadSource, on_delete=models.PROTECT, related_name='leads')
    wants = models.ForeignKey(LeadProduct, on_delete=models.PROTECT, null=True, blank=True, related_name='leads',
                              verbose_name='Wants')
    expected_value = models.DecimalField('Expected value ₹', max_digits=12, decimal_places=2, default=ZERO)
    stage = models.CharField(max_length=12, choices=STAGE_CHOICES, default=NEW)
    handled_by = models.ForeignKey(TeamMember, on_delete=models.PROTECT, null=True, blank=True, related_name='leads',
                                   verbose_name='Handled by')
    next_follow_up = models.DateField('Next follow-up', null=True, blank=True,
                                      help_text='The day to call again. Leave blank once Won or Lost.')
    note = models.CharField(max_length=200, blank=True)

    # ---- Contact, address and other details ----
    email = models.EmailField(blank=True)
    position = models.ForeignKey(Position, on_delete=models.PROTECT, null=True, blank=True, related_name='leads',
                                 verbose_name='Position')
    business_category = models.ForeignKey(BusinessCategory, on_delete=models.PROTECT, null=True, blank=True, related_name='leads',
                                 verbose_name='Primary business category')
    industry = models.ForeignKey(IndustrySector, on_delete=models.PROTECT, null=True, blank=True, related_name='leads',
                                 verbose_name='Industry sector')
    address = models.TextField(blank=True)
    country = models.ForeignKey(Country, on_delete=models.PROTECT, null=True, blank=True, related_name='leads',
                                 verbose_name='Country')
    state = models.ForeignKey(State, on_delete=models.PROTECT, null=True, blank=True, related_name='leads',
                                 verbose_name='State')
    district = models.ForeignKey(District, on_delete=models.PROTECT, null=True, blank=True, related_name='leads',
                                 verbose_name='District')
    region = models.ForeignKey(Region, on_delete=models.PROTECT, null=True, blank=True, related_name='leads',
                                 verbose_name='Region')
    zip_code = models.CharField('Zip code', max_length=12, blank=True)
    gstin = models.CharField('GSTIN', max_length=20, blank=True)
    description = models.TextField(blank=True)
    customer = models.ForeignKey(Customer, on_delete=models.SET_NULL, null=True, blank=True, related_name='leads',
                                 help_text='Filled when a won lead is turned into a job order')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-date', '-id']

    def __str__(self):
        return f'{self.date} · {self.name}'

    @property
    def is_open(self):
        return self.stage in self.OPEN

    @property
    def customer_name(self):
        """Company (or person) name without the " (2)" added for repeat enquiries."""
        return re.sub(r'\s*\(\d+\)$', '', self.company or self.name).strip()

    def make_customer(self):
        """Won lead -> customer: the linked one, else the customer with the same name, else a new one.
        Returns (customer, created). Links the lead to it."""
        customer = self.customer or Customer.objects.filter(name__iexact=self.customer_name).first()
        created = customer is None
        details = {
            'city_id': self.city_id, 'phone': self.phone,
            'email': self.email, 'address': self.address, 'pincode': self.zip_code[:10], 'gstin': self.gstin,
            'contact_person': self.name if self.company and self.company != self.name else '',
            'district_id': self.district_id, 'state_id': self.state_id, 'country_id': self.country_id,
            'region_id': self.region_id, 'business_category_id': self.business_category_id,
            'industry_id': self.industry_id, 'source_id': self.source_id,
        }
        if created:
            customer = Customer.objects.create(name=self.customer_name, **details)
        else:  # fill only what the customer does not have yet
            blank = [k for k, v in details.items() if v and not getattr(customer, k)]
            for k in blank:
                setattr(customer, k, details[k])
            if blank:
                customer.save(update_fields=blank)
        if self.customer_id != customer.pk:
            self.customer = customer
            Lead.objects.filter(pk=self.pk).update(customer=customer)
        return customer, created


class LeadContact(models.Model):
    """Secondary contact person for a lead (name + phone)."""
    lead = models.ForeignKey(Lead, on_delete=models.CASCADE, related_name='contacts')
    name = models.CharField(max_length=100, blank=True)
    phone = models.CharField(max_length=30, blank=True)

    class Meta:
        ordering = ['id']

    def __str__(self):
        return f'{self.name} {self.phone}'.strip()


class LeadEmail(models.Model):
    """Secondary e-mail for a lead (name + e-mail)."""
    lead = models.ForeignKey(Lead, on_delete=models.CASCADE, related_name='emails')
    name = models.CharField(max_length=100, blank=True)
    email = models.EmailField(blank=True)

    class Meta:
        ordering = ['id']

    def __str__(self):
        return f'{self.name} <{self.email}>'
