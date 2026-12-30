from django.db import migrations




class Migration(migrations.Migration):
    dependencies = [('bridge', '0034_seed_scoped_board_references')]
    operations = [migrations.RunPython(migrations.RunPython.noop)]