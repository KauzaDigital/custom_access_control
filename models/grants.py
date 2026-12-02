from odoo import _, Command, api, fields, models
from odoo.exceptions import ValidationError


class AccessProfile(models.Model):
    _inherit = "custom.access.profile"

    grant_group_ids = fields.Many2many(
        "res.groups", relation="custom_access_profile_grant_rel", string="Grupos de aplicación concedidos",
        help="Los grupos nativos se conceden en todas las compañías del usuario.",
    )
    managed_group_id = fields.Many2one("res.groups", copy=False, readonly=True, ondelete="set null")

    @api.constrains("company_id", "grant_group_ids")
    def _check_group_scope(self):
        for profile in self:
            if profile.company_id and profile.grant_group_ids:
                raise ValidationError(_("Los grupos nativos solo se pueden conceder desde un perfil sin compañía."))
            groups = profile.grant_group_ids.all_implied_ids
            if (groups & (self.env.ref("base.group_system") | self.env.ref("base.group_erp_manager")
                          | self.env.ref("base.group_portal") | self.env.ref("base.group_public"))
                    or self.sudo().search_count([("managed_group_id", "in", groups.ids)])):
                raise ValidationError(_("Usa grupos de aplicación, sin grupos administrativos, externos o generados por perfiles."))

    @api.model_create_multi
    def create(self, vals_list):
        if any("managed_group_id" in vals for vals in vals_list):
            raise ValidationError(_("El grupo administrado se genera automáticamente."))
        profiles = super().create(vals_list)
        profiles._sync_grants()
        return profiles

    def write(self, vals):
        if "managed_group_id" in vals:
            raise ValidationError(_("El grupo administrado se genera automáticamente."))
        result = super().write(vals)
        if {"name", "grant_group_ids", "user_ids", "active", "published"} & vals.keys():
            self._sync_grants()
        return result

    def unlink(self):
        groups = self.managed_group_id
        result = super().unlink()
        groups.sudo().unlink()
        self.env.registry.clear_cache()
        return result

    def _sync_grants(self):
        changed = False
        for profile in self.sudo():
            group = profile.managed_group_id
            if not (profile.active and profile.published and profile.grant_group_ids):
                if group:
                    super(AccessProfile, profile).write({"managed_group_id": False})
                    group.unlink()
                    changed = True
                continue
            users = profile.with_context(active_test=False).user_ids.filtered(lambda user: not user.share)
            values = {
                "name": _("Perfil de acceso: %s [%s]", profile.name, profile.id),
                "implied_ids": [Command.set(profile.grant_group_ids.ids)],
                "user_ids": [Command.set(users.ids)],
            }
            if group:
                group.write(values)
            else:
                group = self.env["res.groups"].sudo().create(values)
                super(AccessProfile, profile).write({"managed_group_id": group.id})
            changed = True
        if changed:
            self.env.registry.clear_cache()
