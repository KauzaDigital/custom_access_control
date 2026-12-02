from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    cr.execute("SELECT to_regclass('custom_access_profile_hr_employee_rel')")
    if cr.fetchone()[0]:
        cr.execute("""
            INSERT INTO custom_access_profile_user_rel (profile_id, user_id)
            SELECT DISTINCT relation.custom_access_profile_id, employee.user_id
              FROM custom_access_profile_hr_employee_rel relation
              JOIN hr_employee employee ON employee.id = relation.hr_employee_id
             WHERE employee.user_id IS NOT NULL AND employee.active
            ON CONFLICT DO NOTHING
        """)

    env = api.Environment(cr, SUPERUSER_ID, {})
    env["custom.access.profile"].with_context(active_test=False).search([
        ("grant_group_ids", "!=", False),
    ])._sync_grants()
