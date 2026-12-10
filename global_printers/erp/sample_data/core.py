"""Main toolkit samples: customers, job orders, payments, costing components."""
from erp.models import CostComponent


CUSTOMERS = [
    ('Anand Sweets', 'Indore', '98260 11201', ''),
    ('Bright Future Coaching', 'Indore', '98261 22302', ''),
    ('City Care Hospital', 'Indore', '98262 33403', '23AAACC3333C1Z3'),
    ('Deepak Medical Agency', 'Ujjain', '98263 44504', '23AAACD4444D1Z4'),
    ('Events by Kavya', 'Indore', '98264 55605', ''),
    ('Geeta Garments', 'Dewas', '98265 66706', '23AAACG6666F1Z6'),
    ('Hotel Sunshine', 'Indore', '98266 77807', '23AAACH7777G1Z7'),
    ('Jain Traders', 'Ratlam', '98267 88908', '23AAACJ8888H1Z8'),
    ('Malwa Seeds', 'Dhar', '98268 99009', '23AAACM9999J1Z9'),
    ('New Era Public School', 'Indore', '98269 10110', ''),
    ('Om Builders', 'Indore', '98270 21211', '23AAACO2121K1Z2'),
    ('Patidar Agro Agency', 'Khargone', '98271 32312', ''),
]

# job, size, paper
CB = ('Carton box, 4 colour + lamination', '8 x 6 x 2 inch', '300 gsm duplex')
LH = ('Letterhead, 2 colour', 'A4', '100 gsm bond')
VC = ('Visiting cards', '3.5 x 2 inch', '300 gsm art card')
WC = ('Wedding card with envelope', '7 x 5 inch', '250 gsm card')
CAL = ('Wall calendar, 6 sheets', '17 x 22 inch', '130 gsm art paper')
BR = ('Brochure, 4 colour both sides', 'A4', '130 gsm art paper')
PM = ('Pamphlet, single colour', 'A5', '70 gsm maplitho')
BB = ('Bill book, 2 colour, 100 x 2 pages', 'A5', '60 gsm + carbonless')
BAG = ('Screen printed carry bag', '14 x 18 inch', 'Non-woven')

D, W, C, Q = 'delivered', 'in_work', 'confirmed', 'quote'

# number, date (m, d), customer, kind, qty, rate, your cost, delivery (m, d), status   (year 2026)
JOBS = [
    (101, (7, 4), 'Malwa Seeds', CB, 4000, '6.29', 16750, (7, 11), D),
    (102, (7, 9), 'Om Builders', LH, 7000, '2.58', 10934, (7, 15), D),
    (103, (7, 15), 'Geeta Garments', VC, 4000, '2.18', 5214, (7, 24), D),
    (104, (7, 20), 'Om Builders', WC, 1000, '21.77', 13333, (7, 26), D),
    (105, (7, 22), 'Hotel Sunshine', VC, 2500, '1.06', 1694, (7, 27), D),
    (106, (7, 26), 'Events by Kavya', CAL, 800, '54.00', 27137, (7, 30), D),
    (107, (7, 27), 'New Era Public School', CB, 4000, '6.01', 15729, (8, 8), D),
    (108, (7, 28), 'Hotel Sunshine', LH, 9000, '2.21', 12548, (8, 4), D),
    (109, (7, 29), 'Malwa Seeds', VC, 500, '1.45', 443, (8, 6), D),
    (110, (8, 7), 'Patidar Agro Agency', CAL, 200, '43.00', 6303, (8, 19), D),
    (111, (8, 8), 'Deepak Medical Agency', VC, 2000, '1.34', 1487, (8, 18), D),
    (112, (8, 11), 'Patidar Agro Agency', BR, 8500, '5.50', 30623, (8, 17), D),
    (113, (8, 16), 'Anand Sweets', WC, 400, '30.52', 7891, (8, 23), D),
    (114, (8, 25), 'Patidar Agro Agency', PM, 30000, '0.54', 12272, (9, 3), D),
    (115, (9, 6), 'City Care Hospital', CAL, 700, '63.00', 31340, (9, 14), D),
    (116, (9, 10), 'Jain Traders', BB, 170, '159.00', 18668, (9, 17), D),
    (117, (9, 13), 'Deepak Medical Agency', CB, 18000, '8.84', 106945, (9, 16), D),
    (118, (9, 16), 'Patidar Agro Agency', BB, 20, '103.00', 1397, (9, 27), D),
    (119, (9, 26), 'Events by Kavya', BR, 7500, '6.41', 32849, (10, 3), D),
    (120, (9, 27), 'City Care Hospital', PM, 50000, '0.48', 16477, (10, 8), D),
    (121, (10, 5), 'Deepak Medical Agency', VC, 3500, '1.11', 2285, (10, 9), D),
    (122, (10, 7), 'Patidar Agro Agency', PM, 45000, '0.74', 25187, (10, 14), D),
    (123, (10, 13), 'Patidar Agro Agency', LH, 5000, '1.69', 5889, (10, 16), D),
    (124, (10, 15), 'Om Builders', VC, 1000, '0.98', 567, (10, 23), D),
    (125, (10, 16), 'Om Builders', VC, 3500, '1.93', 4182, (10, 21), D),
    (126, (11, 1), 'Geeta Garments', LH, 1000, '1.76', 1047, (11, 8), D),
    (127, (11, 3), 'Deepak Medical Agency', BB, 20, '156.00', 1947, (11, 14), D),
    (128, (11, 8), 'Hotel Sunshine', VC, 5000, '1.40', 4416, (11, 19), D),
    (129, (11, 9), 'Hotel Sunshine', WC, 300, '40.63', 7475, (11, 20), D),
    (130, (11, 12), 'Hotel Sunshine', PM, 50000, '0.51', 17834, (11, 18), W),
    (131, (11, 13), 'Bright Future Coaching', CAL, 600, '73.00', 29303, (11, 17), D),
    (132, (11, 14), 'Jain Traders', VC, 2500, '1.54', 2416, (11, 24), W),
    (133, (11, 15), 'Malwa Seeds', BAG, 5000, '9.37', 30735, (11, 25), W),
    (134, (11, 17), 'Geeta Garments', LH, 9000, '2.25', 13461, (11, 29), D),
    (135, (11, 19), 'City Care Hospital', BB, 170, '141.00', 16444, (11, 26), W),
    (136, (11, 20), 'City Care Hospital', VC, 5000, '1.85', 5609, (11, 26), C),
    (137, (11, 21), 'Events by Kavya', CB, 16000, '4.37', 47969, (11, 29), Q),
    (138, (11, 22), 'New Era Public School', VC, 2000, '1.18', 1364, (11, 27), Q),
    (139, (11, 23), 'Geeta Garments', VC, 5000, '1.21', 3619, (11, 28), W),
    (140, (11, 24), 'Patidar Agro Agency', WC, 1200, '35.46', 24464, (12, 4), C),
    (141, (11, 25), 'Deepak Medical Agency', VC, 4000, '1.25', 2913, (11, 28), W),
    (142, (11, 27), 'City Care Hospital', LH, 4000, '1.42', 3320, (12, 8), W),
    (143, (11, 28), 'City Care Hospital', LH, 9000, '1.54', 8123, (12, 7), C),
    (144, (11, 29), 'Jain Traders', BB, 90, '88.00', 5206, (12, 4), C),
    (145, (11, 30), 'Malwa Seeds', CAL, 300, '67.00', 12532, (12, 10), C),
    (146, (12, 1), 'New Era Public School', LH, 4000, '1.89', 5238, (12, 9), Q),
]

BT, UPI, CASH, CHQ = 'Bank transfer', 'UPI', 'Cash', 'Cheque'
ADV, BAL = 'Advance', 'Balance'

# date (m, d), job number, amount, mode, note   (year 2026)
PAYMENTS = [
    ((7, 5), 101, 14844, BT, ADV), ((7, 11), 102, 10655, UPI, ADV), ((7, 16), 102, 10656, UPI, BAL),
    ((7, 17), 103, 5145, CASH, ADV), ((7, 22), 104, 12844, CASH, ADV), ((7, 24), 105, 3127, CASH, ADV),
    ((7, 26), 106, 50976, BT, ADV), ((7, 28), 104, 12845, BT, BAL), ((7, 28), 107, 28367, BT, ADV),
    ((7, 29), 108, 23470, UPI, ADV), ((7, 29), 109, 257, BT, ADV), ((8, 7), 110, 3044, BT, ADV),
    ((8, 8), 111, 3162, CASH, ADV), ((8, 13), 112, 55165, UPI, ADV), ((8, 18), 113, 14405, BT, ADV),
    ((8, 23), 110, 7104, CASH, BAL), ((8, 25), 114, 19116, UPI, ADV), ((9, 8), 115, 52038, BT, ADV),
    ((9, 12), 116, 31895, CASH, ADV), ((9, 14), 117, 93881, BT, ADV), ((9, 16), 118, 1215, BT, ADV),
    ((9, 28), 119, 28364, CASH, ADV), ((9, 29), 120, 14160, BT, ADV), ((10, 2), 118, 1216, CHQ, BAL),
    ((10, 7), 121, 1375, BT, ADV), ((10, 9), 122, 39294, UPI, ADV), ((10, 14), 123, 9971, CASH, ADV),
    ((10, 16), 124, 1156, BT, ADV), ((10, 16), 125, 7971, BT, ADV), ((10, 18), 119, 28365, CHQ, BAL),
    ((10, 18), 120, 14160, CHQ, BAL), ((11, 2), 126, 1038, CASH, ADV), ((11, 4), 127, 1104, UPI, ADV),
    ((11, 8), 128, 4130, UPI, ADV), ((11, 10), 129, 7192, CASH, ADV), ((11, 12), 130, 30090, UPI, ADV),
    ((11, 15), 131, 51684, UPI, ADV), ((11, 15), 133, 16585, UPI, ADV), ((11, 16), 127, 2578, CASH, BAL),
    ((11, 16), 132, 4543, BT, ADV), ((11, 18), 134, 11948, CASH, ADV), ((11, 20), 136, 5458, CASH, ADV),
    ((11, 21), 135, 14142, BT, ADV), ((11, 23), 139, 2142, CASH, ADV), ((11, 25), 140, 25106, UPI, ADV),
    ((11, 25), 141, 2950, UPI, ADV), ((11, 27), 128, 4130, BT, BAL), ((11, 29), 129, 7191, CHQ, BAL),
    ((11, 29), 142, 3351, BT, ADV), ((11, 29), 143, 8177, CASH, ADV), ((11, 29), 144, 2804, CASH, ADV),
    ((12, 1), 134, 11947, BT, BAL), ((12, 1), 145, 7115, CASH, ADV),
]

COMPONENTS = [
    ('Die cutting', '350', CostComponent.PER_1000),
    ('Foil stamping', '0.60', CostComponent.PER_COPY),
    ('Spot UV', '1.20', CostComponent.PER_SHEET),
    ('Embossing', '1200', CostComponent.PER_JOB),
]
