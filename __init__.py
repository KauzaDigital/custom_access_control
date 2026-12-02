from . import models
from . import controllers

def uninstall_hook(env):
    profiles = env["custom.access.profile"].sudo().with_context(active_test=False).search([])
    profiles.managed_group_id.unlink()
