from django.db import migrations


    # Edition dates do not establish academic years or effective dates.


class Migration(migrations.Migration):
    dependencies = [('bridge', '0031_indiasourcescope_academic_year_and_more')]
    operations = [migrations.RunPython(migrations.RunPython.noop)]