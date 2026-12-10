"""Paper & Ink Stock Kit samples."""
from datetime import date

from .production import CM, DP, LM, MACHINES, O2, O4


# code, description, unit, opening stock, reorder level, rate
STOCK_ITEMS = [
    ('ART-130', 'Art paper 130 gsm, 23 x 36', 'kg', 900, 400, '92'),
    ('ART-170', 'Art paper 170 gsm, 23 x 36', 'kg', 600, 250, '94'),
    ('CRD-300', 'Art card 300 gsm, 22 x 28', 'kg', 700, 300, '98'),
    ('MAP-70', 'Maplitho 70 gsm, 23 x 36', 'kg', 1200, 500, '78'),
    ('BND-100', 'Bond paper 100 gsm', 'kg', 400, 150, '105'),
    ('DPX-300', 'Duplex board 300 gsm', 'kg', 1500, 600, '56'),
    ('NCR-1', 'Carbonless paper (sets)', 'ream', 60, 25, '620'),
    ('ENV-1', 'Envelopes 9 x 4', 'pcs', 5000, 2000, '1.1'),
    ('INK-C', 'Offset ink cyan', 'kg', 10, 4, '520'),
    ('INK-M', 'Offset ink magenta', 'kg', 10, 4, '540'),
    ('INK-Y', 'Offset ink yellow', 'kg', 10, 4, '500'),
    ('INK-K', 'Offset ink black', 'kg', 15, 5, '420'),
    ('PLT-1', 'Offset plate', 'pcs', 80, 30, '350'),
    ('CHM-1', 'Fountain solution', 'litre', 20, 8, '380'),
    ('LAM-G', 'Lamination film gloss', 'kg', 40, 15, '310'),
    ('LAM-M', 'Lamination film matt', 'kg', 30, 12, '340'),
    ('SCR-I', 'Screen printing ink', 'kg', 12, 5, '680'),
    ('GUM-1', 'Binding gum', 'kg', 25, 10, '140'),
    ('PIN-1', 'Stitching wire', 'kg', 10, 4, '160'),
]
STOCK_PLACES = MACHINES + ['Store']
STOCK_AS_ON = date(2026, 12, 1)  # sample rows are dated "days before" this date, as in the kit

IN, IS, RT = 'inward', 'issue', 'return'
SPT, STORE = 'Screen printing table', 'Store'
# days before 1-Dec-2026, movement, code, qty, machine / place (issue, return) or supplier (inward)
STOCK_MOVES = [
    (150, IS, 'NCR-1', 10, LM), (147, IN, 'INK-Y', 9, 'Supplier'), (146, IS, 'PLT-1', 11, SPT),
    (146, IS, 'BND-100', 32, LM), (146, IS, 'GUM-1', 5, SPT), (144, IS, 'PIN-1', 1, O2), (138, IS, 'SCR-I', 1, STORE),
    (137, IN, 'MAP-70', 577, 'Supplier'), (136, IS, 'CHM-1', 4, SPT), (136, IS, 'LAM-G', 5, STORE),
    (135, IS, 'ART-130', 30, LM), (127, IS, 'GUM-1', 3, O4), (126, IS, 'INK-M', 2, O4), (125, RT, 'INK-C', 1, CM),
    (120, IS, 'MAP-70', 77, STORE), (119, IS, 'SCR-I', 1, DP), (117, IS, 'DPX-300', 272, O4), (117, IS, 'INK-Y', 1, DP),
    (117, IN, 'INK-M', 5, 'Supplier'), (116, RT, 'PIN-1', 1, LM), (116, IS, 'LAM-M', 5, STORE),
    (115, IN, 'BND-100', 318, 'Supplier'), (110, IN, 'GUM-1', 21, 'Supplier'), (110, RT, 'CHM-1', 2, LM),
    (109, IS, 'INK-M', 2, SPT), (109, IS, 'SCR-I', 1, O2), (107, IS, 'CRD-300', 142, O2), (103, IN, 'PIN-1', 3, 'Supplier'),
    (100, IN, 'ART-170', 157, 'Supplier'), (99, IN, 'INK-Y', 5, 'Supplier'), (95, IS, 'INK-C', 1, CM),
    (95, IS, 'BND-100', 74, CM), (93, IN, 'LAM-M', 21, 'Supplier'), (93, IN, 'CHM-1', 7, 'Supplier'),
    (87, IS, 'CHM-1', 4, SPT), (74, IS, 'ART-170', 83, O4), (70, IS, 'ART-170', 44, STORE),
    (68, IN, 'MAP-70', 639, 'Supplier'), (67, IS, 'GUM-1', 4, O2), (66, IS, 'INK-C', 1, SPT),
    (63, IN, 'GUM-1', 25, 'Supplier'), (62, IS, 'GUM-1', 1, STORE), (59, IN, 'ENV-1', 4978, 'Supplier'),
    (59, IN, 'LAM-M', 18, 'Supplier'), (57, IN, 'ART-170', 127, 'Supplier'), (55, IS, 'PLT-1', 13, STORE),
    (54, IS, 'LAM-G', 6, LM), (54, IS, 'GUM-1', 4, O2), (53, IS, 'NCR-1', 1, CM), (52, IN, 'GUM-1', 15, 'Supplier'),
    (48, IN, 'ART-170', 613, 'Supplier'), (47, RT, 'SCR-I', 1, O4), (45, IN, 'SCR-I', 4, 'Supplier'),
    (44, IS, 'CRD-300', 61, SPT), (40, RT, 'MAP-70', 146, O2), (40, IS, 'PIN-1', 1, SPT), (39, IS, 'PIN-1', 2, DP),
    (33, IS, 'NCR-1', 6, O2), (29, IS, 'INK-C', 2, SPT), (29, RT, 'INK-Y', 1, O4), (28, IS, 'LAM-G', 5, O4),
    (25, IS, 'CRD-300', 130, DP), (23, RT, 'BND-100', 9, O2), (23, IS, 'INK-K', 2, STORE), (20, IS, 'GUM-1', 5, STORE),
    (16, IN, 'SCR-I', 15, 'Supplier'), (9, IS, 'GUM-1', 1, O2), (6, IN, 'INK-C', 3, 'Supplier'),
    (4, IN, 'GUM-1', 14, 'Supplier'), (1, IS, 'NCR-1', 4, LM),
]
