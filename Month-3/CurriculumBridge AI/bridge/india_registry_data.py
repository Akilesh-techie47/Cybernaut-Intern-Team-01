"""Version 1 India registry. Directory listings are historical, not affiliation claims."""
JURISDICTION_SOURCE = ''
BOARD_DIRECTORY = ''
STATES = (
    ('AP','Andhra Pradesh'),('AR','Arunachal Pradesh'),('AS','Assam'),('BR','Bihar'),
    ('CG','Chhattisgarh'),('GA','Goa'),('GJ','Gujarat'),('HR','Haryana'),
    ('HP','Himachal Pradesh'),('JH','Jharkhand'),('KA','Karnataka'),('KL','Kerala'),
    ('MP','Madhya Pradesh'),('MH','Maharashtra'),('MN','Manipur'),('ML','Meghalaya'),
    ('MZ','Mizoram'),('NL','Nagaland'),('OD','Odisha'),('PB','Punjab'),('RJ','Rajasthan'),
    ('SK','Sikkim'),('TN','Tamil Nadu'),('TS','Telangana'),('TR','Tripura'),
    ('UP','Uttar Pradesh'),('UK','Uttarakhand'),('WB','West Bengal'),
)
TERRITORIES = (
    ('AN','Andaman and Nicobar Islands'),('CH','Chandigarh'),
    ('DH','Dadra and Nagar Haveli and Daman and Diu'),('DL','Delhi'),
    ('JK','Jammu and Kashmir'),('LA','Ladakh'),('LD','Lakshadweep'),('PY','Puducherry'),
)
# Historical directory labels. Current authority and grade remit need review.
REGIONAL = {
    'AP': ('Board of Secondary Education, Andhra Pradesh','Board of Intermediate Education, Andhra Pradesh'),
    'AS': ('Board of Secondary Education, Assam','Assam Higher Secondary Education Council'),
    'BR': ('Bihar School Examination Board',),
    'CG': ('Chhattisgarh Madhyamik Shiksha Mandal',),
    'GA': ('Goa Board of Secondary and Higher Secondary Education',),
    'GJ': ('Gujarat Secondary and Higher Secondary Education Board',),
    'HR': ('Board of School Education, Haryana',),
    'HP': ('Himachal Pradesh Board of School Education',),
    'JH': ('Jharkhand Academic Council',),
    'KA': ('Karnataka Secondary Education Examination Board',),
    'KL': ('Board of Public Examination, Kerala','Board of Higher Secondary Education, Kerala'),
    'MP': ('Board of Secondary Education, Madhya Pradesh',),
    'MH': ('Maharashtra State Board of Secondary and Higher Secondary Education',),
    'MN': ('Board of Secondary Education, Manipur','Council of Higher Secondary Education, Manipur'),
    'ML': ('Meghalaya Board of School Education',),
    'MZ': ('Mizoram Board of School Education',),
    'NL': ('Nagaland Board of School Education',),
    'OD': ('Board of Secondary Education, Odisha','Council of Higher Secondary Education, Odisha'),
    'PB': ('Punjab School Education Board',),
    'RJ': ('Board of Secondary Education, Rajasthan',),
    'SK': ('Board of Open Schooling and Skill Education, Sikkim',),
    'TN': ('State Common Board of School Education, Tamil Nadu',),
    'TS': ('Board of Secondary Education, Telangana',),
    'TR': ('Tripura Board of Secondary Education',),
    'UP': ('Board of High School and Intermediate Education, Uttar Pradesh',),
    'UK': ('Uttarakhand Board of School Education',),
    'WB': ('West Bengal Board of Primary Education','West Bengal Board of Secondary Education',
           'West Bengal Council of Higher Secondary Education'),
    'DL': ('Delhi Board of School Education',),
    'JK': ('Jammu and Kashmir Board of School Education',),
}
NATIONAL = (
    ('CBSE','board','',''),
    ('CISCE','board','',''),
    ('NIOS','board','',''),
    ('NCERT','resource','',''),
    ('NTSE','exam','',''),
)