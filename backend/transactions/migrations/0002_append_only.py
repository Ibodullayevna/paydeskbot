from django.db import migrations

FORWARD = """
CREATE TRIGGER ledger_append_only BEFORE UPDATE OR DELETE ON transactions_transaction
    FOR EACH ROW EXECUTE FUNCTION paydesk_append_only();
"""
REVERSE = "DROP TRIGGER ledger_append_only ON transactions_transaction;"


class Migration(migrations.Migration):
    dependencies = [("transactions", "0001_initial"), ("audit", "0002_append_only")]
    operations = [migrations.RunSQL(FORWARD, REVERSE)]
