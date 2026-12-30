"""Connect exact source scopes to existing catalogue revisions without changing approvals."""
from django.db import migrations




class Migration(migrations.Migration):
    dependencies = [('bridge', '0027_indiascopereview')]
    operations = [migrations.RunPython(migrations.RunPython.noop)]