from django.db import migrations
from bridge.india_registry import populate_registry


class Migration(migrations.Migration):
    dependencies = [('bridge', '0023_indiaauthority_indiajurisdiction_indiaboardlisting_and_more')]
    operations = [migrations.RunPython(migrations.RunPython.noop)]