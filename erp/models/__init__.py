"""
ERP data for GLOBAL PRINTERS, one file per module:

    core.py        business settings, users, customers, job orders, payments
    production.py  Job Card & Delivery Kit
    stock.py       Paper & Ink Stock Kit
    leads.py       Leads & Repeat Customer Kit
    purchase.py    Purchase & Supplier Ledger Kit
    outsource.py   Outsource work (plate, lamination, binding ... given outside)

Import from here: `from erp.models import JobOrder`.
"""
from .base import ZERO
from .core import (BusinessSettings, CostComponent, Customer, CustomerRate, CustomerRateHistory, Department, JobOrder, Payment, Section, UserProfile,
                   can, erp_permission, user_rights)
from .leads import (BusinessCategory, City, Country, District, IndustrySector, Lead, LeadContact, LeadEmail, LeadProduct,
                    LeadSource, Position, Region, State, TeamMember)
from .production import (CustomerInward, InwardMapping, JobCard, JobMaterial, MaterialIssue, MaterialIssueLine, JobType, Machine, MachineType, Operator, OperatorType, next_machine_code, next_operator_code, output_rate, waste_percent)
from .purchase import Purchase, PurchaseOrder, Supplier, next_vendor_code
from .outsource import OutsourceWork, OutsourceWorkType
from .products import (COVER_STEPS, CoverPaper, CoverRoute, CoverSize, CutSize, CoverStock, Finish, JobCardLayout, Product, ProductCategory, PaperType, ProductType, ProductSection,
                       ProductSubCategory, next_product_code)
from .stock import ItemCategory, ItemSection, ItemSubCategory, StockItem, StockMovement, StockPlace, make_item_code

__all__ = [
    'ZERO', 'BusinessSettings', 'CostComponent', 'Customer', 'CustomerRate', 'CustomerRateHistory', 'Department', 'Section', 'JobOrder', 'Payment', 'UserProfile', 'erp_permission', 'user_rights', 'can',
    'CustomerInward', 'InwardMapping', 'JobCard', 'JobMaterial', 'MaterialIssue', 'MaterialIssueLine', 'JobType', 'Machine', 'MachineType', 'Operator', 'OperatorType', 'next_machine_code', 'next_operator_code', 'output_rate', 'waste_percent',
    'COVER_STEPS', 'CoverPaper', 'CoverRoute', 'CoverSize', 'CutSize', 'CoverStock', 'Finish', 'JobCardLayout', 'Product', 'ProductCategory', 'PaperType', 'ProductType', 'ProductSection', 'ProductSubCategory', 'next_product_code', 'ItemCategory', 'ItemSection', 'ItemSubCategory', 'StockItem', 'StockMovement', 'StockPlace', 'make_item_code',
    'Lead', 'LeadProduct', 'LeadSource', 'TeamMember', 'LeadContact', 'LeadEmail', 'Position', 'BusinessCategory',
    'IndustrySector', 'Country', 'State', 'District', 'City', 'Region',
    'Purchase', 'PurchaseOrder', 'Supplier', 'next_vendor_code', 'OutsourceWork', 'OutsourceWorkType',
]
