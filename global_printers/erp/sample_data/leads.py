"""Leads & Repeat Customer Kit samples."""
from datetime import date


LEAD_SOURCES = ['Reference', 'Walk-in', 'Phone call', 'Online listing', 'Old customer', 'Designer / agency',
                'Sales visit']
LEAD_PRODUCTS = ['Brochures and pamphlets', 'Visiting cards', 'Bill books', 'Letterheads and envelopes',
                 'Wedding cards', 'Carton boxes', 'Calendars and diaries', 'Carry bags']
TEAM = ['Vishal', 'Rekha', 'Nitin']
LEADS_AS_ON = date(2026, 12, 2)  # the kit PDF's as-on date; sample dates are "days before" it

NEG, CON, NEW, WON, LOST = 'negotiation', 'contacted', 'new', 'won', 'lost'
# days before 2-Dec-2026, name, phone, city, source, wants, expected ₹, stage, handled by,
# next follow-up (days from 2-Dec-2026, None = blank)
LEADS = [
    (136, 'Shree Ram Kirana', '99139 91726', 'Ujjain', 'Sales visit', 'Brochures and pamphlets', 7900, NEG, 'Nitin', -1),
    (134, 'Apna Bazaar', '99650 53420', 'Mhow', 'Old customer', 'Carry bags', 12100, WON, 'Vishal', None),
    (133, 'Vidya Coaching Classes', '97205 87517', 'Dhar', 'Phone call', 'Bill books', 41100, WON, 'Vishal', None),
    (132, 'Sai Dental Clinic', '99260 96855', 'Ujjain', 'Phone call', 'Carry bags', 54200, LOST, 'Nitin', None),
    (131, 'Royal Caterers', '99929 66884', 'Indore', 'Online listing', 'Calendars and diaries', 37100, LOST, 'Vishal', None),
    (128, 'Pragati Builders', '99641 21302', 'Dewas', 'Old customer', 'Wedding cards', 8800, WON, 'Nitin', None),
    (127, 'Maa Durga Jewellers', '99404 14977', 'Dewas', 'Reference', 'Visiting cards', 54500, WON, 'Vishal', None),
    (125, 'Fresh Farm Dairy', '98382 25537', 'Sanwer', 'Phone call', 'Carry bags', 51000, CON, 'Rekha', -2),
    (124, 'Kids Zone School', '97380 37013', 'Khargone', 'Walk-in', 'Calendars and diaries', 17500, CON, 'Nitin', -2),
    (121, 'Sharma Electricals', '98340 62155', 'Mhow', 'Reference', 'Bill books', 33400, WON, 'Vishal', None),
    (120, 'Tulsi Ayurveda', '97209 97772', 'Ratlam', 'Phone call', 'Letterheads and envelopes', 22400, WON, 'Vishal', None),
    (119, 'Green Valley Resort', '98593 39473', 'Indore', 'Online listing', 'Brochures and pamphlets', 8000, LOST, 'Vishal', None),
    (118, 'Star Mobile Gallery', '99511 76956', 'Ujjain', 'Old customer', 'Carton boxes', 17700, WON, 'Vishal', None),
    (117, 'Balaji Tent House', '98601 30265', 'Ratlam', 'Reference', 'Visiting cards', 42700, WON, 'Vishal', None),
    (116, 'Unity Pathology Lab', '98701 36347', 'Khargone', 'Online listing', 'Visiting cards', 3300, WON, 'Rekha', None),
    (106, 'Ganpati Tiles', '98069 80544', 'Dewas', 'Old customer', 'Bill books', 42300, CON, 'Vishal', 3),
    (104, 'Mohan Namkeen', '98098 72767', 'Dhar', 'Sales visit', 'Visiting cards', 30200, NEG, 'Rekha', -1),
    (103, 'Lotus Boutique', '97040 37197', 'Sanwer', 'Designer / agency', 'Bill books', 18900, CON, 'Nitin', 1),
    (92, 'Speed Courier', '99960 73037', 'Sanwer', 'Phone call', 'Carry bags', 51100, WON, 'Nitin', None),
    (91, 'Arihant Opticals', '98776 77900', 'Ujjain', 'Walk-in', 'Bill books', 37400, WON, 'Vishal', None),
    (77, 'Shakti Gym', '99612 21561', 'Ratlam', 'Walk-in', 'Letterheads and envelopes', 37600, WON, 'Nitin', None),
    (76, 'Nirmal Photo Studio', '97247 43585', 'Dewas', 'Online listing', 'Carry bags', 26600, LOST, 'Vishal', None),
    (75, 'Shree Ram Kirana (2)', '99842 44960', 'Sanwer', 'Walk-in', 'Visiting cards', 48800, NEG, 'Rekha', 5),
    (67, 'Apna Bazaar (2)', '98587 68653', 'Mhow', 'Phone call', 'Letterheads and envelopes', 16100, NEG, 'Rekha', -1),
    (66, 'Vidya Coaching Classes (2)', '98779 41445', 'Dhar', 'Old customer', 'Brochures and pamphlets', 57000, NEG, 'Rekha', 2),
    (64, 'Sai Dental Clinic (2)', '97639 37988', 'Dewas', 'Walk-in', 'Letterheads and envelopes', 17500, LOST, 'Rekha', None),
    (46, 'Royal Caterers (2)', '99174 34409', 'Dhar', 'Sales visit', 'Visiting cards', 50900, WON, 'Nitin', None),
    (45, 'Pragati Builders (2)', '97423 67099', 'Dhar', 'Old customer', 'Wedding cards', 8000, WON, 'Nitin', None),
    (42, 'Maa Durga Jewellers (2)', '98610 16721', 'Khargone', 'Old customer', 'Carry bags', 38800, WON, 'Nitin', None),
    (40, 'Fresh Farm Dairy (2)', '99655 23966', 'Indore', 'Designer / agency', 'Carry bags', 30200, WON, 'Vishal', None),
    (39, 'Kids Zone School (2)', '99961 36946', 'Sanwer', 'Designer / agency', 'Visiting cards', 41600, NEG, 'Nitin', 8),
    (36, 'Sharma Electricals (2)', '97603 34407', 'Mhow', 'Reference', 'Visiting cards', 17700, WON, 'Vishal', None),
    (34, 'Tulsi Ayurveda (2)', '98316 34271', 'Indore', 'Designer / agency', 'Carton boxes', 14300, CON, 'Vishal', 6),
    (32, 'Green Valley Resort (2)', '97241 11503', 'Ujjain', 'Walk-in', 'Visiting cards', 55900, WON, 'Nitin', None),
    (30, 'Star Mobile Gallery (2)', '98626 15155', 'Ujjain', 'Reference', 'Wedding cards', 4000, NEW, 'Nitin', -2),
    (29, 'Balaji Tent House (2)', '99737 96136', 'Ratlam', 'Phone call', 'Wedding cards', 25400, WON, 'Vishal', None),
    (25, 'Unity Pathology Lab (2)', '99560 52094', 'Sanwer', 'Sales visit', 'Calendars and diaries', 57000, WON, 'Nitin', None),
    (24, 'Ganpati Tiles (2)', '99718 53109', 'Sanwer', 'Phone call', 'Letterheads and envelopes', 27900, WON, 'Nitin', None),
    (22, 'Mohan Namkeen (2)', '98986 12203', 'Dewas', 'Online listing', 'Brochures and pamphlets', 54500, WON, 'Vishal', None),
    (20, 'Lotus Boutique (2)', '97309 68163', 'Ujjain', 'Online listing', 'Visiting cards', 9600, NEG, 'Nitin', -1),
    (15, 'Speed Courier (2)', '99831 95893', 'Khargone', 'Walk-in', 'Carry bags', 46400, WON, 'Vishal', None),
    (13, 'Arihant Opticals (2)', '97419 61304', 'Ujjain', 'Walk-in', 'Brochures and pamphlets', 55100, CON, 'Nitin', 3),
    (9, 'Shakti Gym (2)', '98771 14984', 'Ujjain', 'Walk-in', 'Visiting cards', 34600, NEW, 'Rekha', -1),
    (1, 'Nirmal Photo Studio (2)', '97091 56826', 'Mhow', 'Phone call', 'Wedding cards', 40800, WON, 'Nitin', None),
]
