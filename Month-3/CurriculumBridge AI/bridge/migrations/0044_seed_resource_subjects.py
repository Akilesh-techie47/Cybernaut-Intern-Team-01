from django.db import migrations

SUBJECTS = {'mathematics': 'Mathematics', 'science': 'Science', 'social-science': 'Social Science', 'english': 'English', 'tamil': 'Tamil', 'hindi': 'Hindi', 'telugu': 'Telugu', 'malayalam': 'Malayalam', 'kannada': 'Kannada', 'bengali': 'Bengali', 'marathi': 'Marathi', 'gujarati': 'Gujarati', 'language': 'Language', 'multiple-subjects': 'Multiple subjects', 'basic-science': 'Basic Science', 'physics': 'Physics', 'chemistry': 'Chemistry', 'biology': 'Biology', 'computer-science': 'Computer Science', 'computer-applications': 'Computer Applications', 'information-technology': 'Information Technology', 'artificial-intelligence': 'Artificial Intelligence', 'informatics-practices': 'Informatics Practices', 'biotechnology': 'Biotechnology', 'home-science': 'Home Science', 'physical-education': 'Physical Education', 'ncc': 'NCC', 'painting': 'Painting', 'music': 'Music', 'accountancy': 'Accountancy', 'bookkeeping': 'Bookkeeping', 'business-studies': 'Business Studies', 'economics': 'Economics', 'entrepreneurship': 'Entrepreneurship', 'applied-mathematics': 'Applied Mathematics', 'history': 'History', 'geography': 'Geography', 'political-science': 'Political Science', 'sociology': 'Sociology', 'psychology': 'Psychology', 'philosophy': 'Philosophy', 'legal-studies': 'Legal Studies', 'fine-arts': 'Fine Arts', 'ict': 'ICT', 'value-education': 'Value Education'}

SUBJECTS['unspecified'] = 'Subject not specified'


class Migration(migrations.Migration):
    dependencies = [('bridge', '0043_resourcesubject_alter_learningresource_medium_and_more')]
    operations = [migrations.RunPython(migrations.RunPython.noop)]
