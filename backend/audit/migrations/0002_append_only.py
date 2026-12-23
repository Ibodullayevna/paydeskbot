from django.db import migrations

# One shared function: any table with this trigger can only ever be appended to.
FORWARD = """
CREATE FUNCTION paydesk_append_only() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION '% is append-only', TG_TABLE_NAME USING ERRCODE = 'integrity_constraint_violation';
END $$;
CREATE TRIGGER audit_log_append_only BEFORE UPDATE OR DELETE ON audit_auditlog
    FOR EACH ROW EXECUTE FUNCTION paydesk_append_only();
"""
REVERSE = """
DROP TRIGGER audit_log_append_only ON audit_auditlog;
DROP FUNCTION paydesk_append_only();
"""


class Migration(migrations.Migration):
    dependencies = [("audit", "0001_initial")]
    operations = [migrations.RunSQL(FORWARD, REVERSE)]
