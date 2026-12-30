from django.db import migrations
from bridge.india_directory_links import DIRECTORY_WEBSITES




class Migration(migrations.Migration):
    dependencies = [('bridge', '0029_refresh_india_source_links')]
    operations = [migrations.RunPython(migrations.RunPython.noop)]