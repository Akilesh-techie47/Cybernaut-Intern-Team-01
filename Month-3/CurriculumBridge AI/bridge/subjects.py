"""Canonical subject identifiers for resource classification."""
SUBJECTS = {'mathematics':'Mathematics','science':'Science','social-science':'Social Science',
            'english':'English','tamil':'Tamil','hindi':'Hindi','telugu':'Telugu',
            'malayalam':'Malayalam','kannada':'Kannada','bengali':'Bengali',
            'marathi':'Marathi','gujarati':'Gujarati','language':'Language','unspecified':'Subject not specified','multiple-subjects':'Multiple subjects',
            'basic-science':'Basic Science','physics':'Physics','chemistry':'Chemistry','biology':'Biology',
            'computer-science':'Computer Science','computer-applications':'Computer Applications',
            'information-technology':'Information Technology','artificial-intelligence':'Artificial Intelligence',
            'informatics-practices':'Informatics Practices','biotechnology':'Biotechnology',
            'home-science':'Home Science','physical-education':'Physical Education','ncc':'NCC',
            'painting':'Painting','music':'Music','accountancy':'Accountancy','bookkeeping':'Bookkeeping',
            'business-studies':'Business Studies','economics':'Economics','entrepreneurship':'Entrepreneurship',
            'applied-mathematics':'Applied Mathematics','history':'History','geography':'Geography',
            'political-science':'Political Science','sociology':'Sociology','psychology':'Psychology',
            'philosophy':'Philosophy','legal-studies':'Legal Studies','fine-arts':'Fine Arts',
            'ict':'ICT','value-education':'Value Education'}
ALIASES = {'math':'mathematics','maths':'mathematics','mathematics':'mathematics',
           'it':'information-technology','ai':'artificial-intelligence','social studies':'social-science','social science':'social-science',
           **{v.casefold(): k for k,v in SUBJECTS.items()}}

def subject_id(value):
    return ALIASES.get(' '.join(str(value).casefold().replace('-', ' ').split()), '')
