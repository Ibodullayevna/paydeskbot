from django.db import migrations

FORWARD = """
CREATE FUNCTION paydesk_settlement_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    reversal text[] := ARRAY['status', 'reversed_by_id', 'reversed_at', 'reversal_reason', 'updated_at'];
BEGIN
    IF OLD.status = 'PENDING' AND TG_OP = 'UPDATE' THEN
        RETURN NEW;
    END IF;
    IF TG_OP = 'UPDATE' AND OLD.status = 'APPROVED' AND NEW.status = 'REVERSED'
       AND to_jsonb(NEW) - reversal = to_jsonb(OLD) - reversal THEN
        RETURN NEW;
    END IF;
    RAISE EXCEPTION 'settlement % is final', OLD.id USING ERRCODE = 'integrity_constraint_violation';
END $$;
CREATE TRIGGER settlement_guard BEFORE UPDATE OR DELETE ON settlements_settlement
    FOR EACH ROW EXECUTE FUNCTION paydesk_settlement_guard();
CREATE TRIGGER adjustment_append_only BEFORE UPDATE OR DELETE ON settlements_adjustment
    FOR EACH ROW EXECUTE FUNCTION paydesk_append_only();
"""
REVERSE = """
DROP TRIGGER adjustment_append_only ON settlements_adjustment;
DROP TRIGGER settlement_guard ON settlements_settlement;
DROP FUNCTION paydesk_settlement_guard();
"""


class Migration(migrations.Migration):
    dependencies = [("settlements", "0001_initial"), ("audit", "0002_append_only")]
    operations = [migrations.RunSQL(FORWARD, REVERSE)]
