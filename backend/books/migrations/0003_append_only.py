from django.db import migrations

# The ledger and the final reports can only ever be appended to, whatever the application does.
TABLES = ("books_entry", "books_dayreport")
FORWARD = [
    f"CREATE TRIGGER {table}_append_only BEFORE UPDATE OR DELETE ON {table} "
    "FOR EACH ROW EXECUTE FUNCTION paydesk_append_only();"
    for table in TABLES
]
REVERSE = [f"DROP TRIGGER {table}_append_only ON {table};" for table in TABLES]


class Migration(migrations.Migration):
    dependencies = [("books", "0002_initial"), ("audit", "0002_append_only")]
    operations = [migrations.RunSQL(FORWARD, REVERSE)]
