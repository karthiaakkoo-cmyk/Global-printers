"""Job Card & Delivery Kit samples."""



MACHINES = ['Offset 4 colour', 'Offset 2 colour', 'Digital press', 'Screen printing table', 'Cutting machine',
            'Lamination machine']
# machine -> machine type (types come from migration 0017)
MACHINE_TYPE_OF = {'Offset 4 colour': 'Multicolour offset', 'Offset 2 colour': 'Multicolour offset',
                   'Digital press': 'Digital printing', 'Screen printing table': 'Screen printing',
                   'Cutting machine': 'Paper cutting', 'Lamination machine': 'Lamination'}
OPERATORS = ['Mahesh', 'Irfan', 'Santosh', 'Gopal', 'Ajay']

O4, O2, DP, SP, CM, LM = MACHINES
J_BRO, J_CAR, J_WED, J_PAM = 'Brochure A4, 4 colour', 'Carton box 4 colour', 'Wedding cards', 'Pamphlet A5 single colour'
J_BAG, J_BB, J_VIS, J_LET = 'Carry bag screen print', 'Bill books 100 x 2', 'Visiting cards', 'Letterhead 2 colour'
DONE, RUN, HOLD, PLAN = 'done', 'running', 'on_hold', 'planned'

# number, date (m, d), customer, job, machine, operator, planned, good, waste, hours, needed by (m, d), status
JOB_CARDS = [
    (201, (7, 10), 'Anand Sweets', J_BRO, SP, 'Santosh', 6850, 6837, 437, '2.3', (7, 11), DONE),
    (202, (7, 11), 'Geeta Garments', J_CAR, O4, 'Santosh', 7650, 7596, 515, '3.3', (7, 12), DONE),
    (203, (7, 19), 'City Care Hospital', J_WED, DP, 'Santosh', 590, 577, 25, '2.1', (7, 22), DONE),
    (204, (7, 21), 'Anand Sweets', J_PAM, O4, 'Santosh', 16250, 15956, 726, '2.6', (7, 22), DONE),
    (205, (7, 23), 'Bright Future Coaching', J_BAG, LM, 'Gopal', 2300, 2297, 123, '9.3', (7, 24), DONE),
    (206, (7, 29), 'City Care Hospital', J_BB, LM, 'Mahesh', 128, 125, 2, '13.0', (7, 31), DONE),
    (207, (7, 30), 'Hotel Sunshine', J_BRO, O4, 'Santosh', 8650, 8570, 507, '2.2', (8, 2), DONE),
    (208, (8, 1), 'Deepak Medical Agency', J_CAR, CM, 'Santosh', 15250, 15207, 649, '7.6', (8, 3), DONE),
    (209, (8, 13), 'Deepak Medical Agency', J_WED, CM, 'Gopal', 265, 262, 11, '1.0', (8, 17), DONE),
    (210, (8, 15), 'Geeta Garments', J_VIS, CM, 'Mahesh', 3650, 3621, 142, '1.7', (8, 19), DONE),
    (211, (8, 17), 'New Era Public School', J_BRO, DP, 'Santosh', 5500, 5457, 361, '1.7', (8, 19), DONE),
    (212, (8, 24), 'Malwa Seeds', J_LET, O4, 'Irfan', 5050, 4993, 229, '1.4', (8, 26), DONE),
    (213, (9, 5), 'Jain Traders', J_BAG, O4, 'Santosh', 3650, 3586, 66, '15.7', (9, 8), DONE),
    (214, (9, 6), 'Anand Sweets', J_BB, DP, 'Mahesh', 20, 19, 0, '1.6', (9, 7), DONE),
    (215, (9, 10), 'Bright Future Coaching', J_BRO, O4, 'Gopal', 2350, 2293, 65, '0.6', (9, 12), DONE),
    (216, (9, 11), 'Anand Sweets', J_BRO, O2, 'Ajay', 6400, 6291, 431, '2.1', (9, 14), DONE),
    (217, (9, 12), 'Hotel Sunshine', J_WED, SP, 'Mahesh', 915, 898, 41, '3.7', (9, 15), DONE),
    (218, (9, 13), 'City Care Hospital', J_VIS, CM, 'Irfan', 725, 716, 21, '0.5', (9, 17), DONE),
    (219, (9, 16), 'Om Builders', J_WED, O2, 'Gopal', 1110, 1103, 16, '3.9', (9, 19), DONE),
    (220, (9, 19), 'Jain Traders', J_BB, CM, 'Gopal', 74, 74, 4, '5.7', (9, 21), DONE),
    (221, (9, 23), 'Events by Kavya', J_BB, SP, 'Mahesh', 65, 64, 2, '6.4', (9, 25), DONE),
    (222, (9, 29), 'Jain Traders', J_BB, CM, 'Irfan', 56, 55, 2, '5.0', (10, 2), DONE),
    (223, (10, 2), 'Geeta Garments', J_LET, SP, 'Mahesh', 7750, 7702, 250, '2.2', (10, 6), DONE),
    (224, (10, 3), 'Events by Kavya', J_VIS, DP, 'Gopal', 4100, 4079, 58, '1.6', (10, 6), DONE),
    (225, (10, 4), 'New Era Public School', J_BB, CM, 'Irfan', 56, 55, 1, '4.6', (10, 8), DONE),
    (226, (10, 5), 'Deepak Medical Agency', J_VIS, CM, 'Santosh', 5000, 4886, 288, '1.9', (10, 9), DONE),
    (227, (10, 10), 'Deepak Medical Agency', J_CAR, DP, 'Mahesh', 8600, 8522, 294, '4.2', (10, 11), DONE),
    (228, (10, 13), 'Patidar Agro Agency', J_BRO, DP, 'Gopal', 5950, 5825, 203, '1.9', (10, 15), DONE),
    (229, (10, 14), 'Deepak Medical Agency', J_CAR, O2, 'Gopal', 6700, 6608, 363, '3.0', (10, 15), DONE),
    (230, (10, 16), 'Jain Traders', J_BAG, LM, 'Gopal', 1850, 1818, 105, '8.9', (10, 17), DONE),
    (231, (10, 18), 'Jain Traders', J_BB, DP, 'Irfan', 83, 82, 1, '7.1', (10, 21), DONE),
    (232, (10, 19), 'Om Builders', J_CAR, SP, 'Mahesh', 6700, 6574, 71, '2.5', (10, 21), DONE),
    (233, (10, 20), 'Anand Sweets', J_BAG, O4, 'Santosh', 500, 498, 10, '2.0', (10, 24), DONE),
    (234, (10, 22), 'Om Builders', J_BRO, SP, 'Ajay', 1900, 1861, 92, '0.6', (10, 25), DONE),
    (235, (10, 29), 'Malwa Seeds', J_BRO, DP, 'Ajay', 10000, 0, 0, '0', (10, 30), HOLD),
    (236, (11, 1), 'Malwa Seeds', J_BRO, O4, 'Mahesh', 4600, 4556, 294, '1.6', (11, 4), DONE),
    (237, (11, 5), 'Deepak Medical Agency', J_PAM, O4, 'Ajay', 38750, 37928, 2151, '6.8', (11, 6), DONE),
    (238, (11, 8), 'Bright Future Coaching', J_PAM, O4, 'Gopal', 41000, 40218, 693, '7.3', (11, 9), DONE),
    (239, (11, 14), 'Events by Kavya', J_BAG, O4, 'Ajay', 1400, 1365, 81, '5.0', (11, 15), DONE),
    (240, (11, 20), 'New Era Public School', J_VIS, DP, 'Ajay', 1400, 1381, 80, '0.6', (11, 21), DONE),
    (241, (11, 22), 'Geeta Garments', J_CAR, LM, 'Gopal', 2900, 2841, 47, '1.2', (11, 23), DONE),
    (242, (11, 23), 'Patidar Agro Agency', J_BAG, CM, 'Irfan', 950, 936, 26, '4.6', (11, 24), DONE),
    (243, (11, 24), 'Patidar Agro Agency', J_PAM, SP, 'Mahesh', 7250, 7104, 367, '1.4', (11, 25), DONE),
    (244, (11, 25), 'Events by Kavya', J_CAR, CM, 'Irfan', 1950, 1924, 67, '0.9', (11, 29), DONE),
    (245, (11, 26), 'Deepak Medical Agency', J_BB, CM, 'Mahesh', 83, 83, 4, '7.4', (11, 28), DONE),
    (246, (11, 27), 'Deepak Medical Agency', J_BAG, O4, 'Irfan', 1850, 1827, 108, '8.2', (11, 28), DONE),
    (247, (11, 28), 'Patidar Agro Agency', J_WED, O4, 'Ajay', 265, 168, 8, '0.6', (11, 29), RUN),
    (248, (11, 29), 'Om Builders', J_BRO, O2, 'Santosh', 10000, 5782, 520, '1.7', (12, 2), RUN),
    (249, (11, 30), 'City Care Hospital', J_LET, SP, 'Ajay', 4600, 3043, 76, '0.7', (12, 2), RUN),
    (250, (12, 1), 'Anand Sweets', J_BAG, O2, 'Gopal', 4550, 0, 0, '0', (12, 5), HOLD),
    (251, (12, 2), 'Deepak Medical Agency', J_CAR, O2, 'Mahesh', 3850, 0, 0, '0', (12, 6), PLAN),
    (252, (12, 3), 'Hotel Sunshine', J_PAM, LM, 'Santosh', 14000, 0, 0, '0', (12, 6), PLAN),
]
