import ast

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError
from odoo.fields import Domain


class AccessProfile(models.Model):
    _name = "custom.access.profile"
    _description = "Perfil de acceso"
    _order = "name, id"

    name = fields.Char(required=True, string="Nombre")
    active = fields.Boolean(default=True, string="Activo")
    published = fields.Boolean(string="Publicado")
    company_id = fields.Many2one("res.company", string="Compañía")
    rule_ids = fields.One2many("custom.access.rule", "profile_id", string="Reglas")
    user_ids = fields.Many2many(
        "res.users", relation="custom_access_profile_user_rel",
        column1="profile_id", column2="user_id", string="Usuarios",
    )

    @api.model
    def _effective(self):
        profiles = self.sudo()
        if self.env.su or self.env.user.has_group("base.group_system"):
            return profiles.browse()
        return profiles.search([
            ("published", "=", True),
            ("user_ids", "in", [self.env.uid]),
            ("company_id", "in", [False, self.env.company.id]),
        ])


class AccessRule(models.Model):
    _name = "custom.access.rule"
    _description = "Regla de acceso"

    profile_id = fields.Many2one("custom.access.profile", required=True, ondelete="cascade")
    kind = fields.Selection([
        ("menu", "Ocultar menú o aplicación"),
        ("view_hide", "Ocultar vista"),
        ("view_readonly", "Vista de solo lectura"),
        ("hide", "Ocultar campo, botón, pestaña o sección"),
        ("readonly", "Campo de solo lectura"),
        ("actions", "Ocultar menú Acción"),
        ("binding", "Ocultar acción contextual o reporte"),
        ("filter", "Filtro inicial"),
        ("action_domain", "Dominio de acción"),
        ("record_domain", "Dominio obligatorio de registros"),
        ("deny", "Bloquear operación del modelo"),
    ], required=True, string="Control")
    model_id = fields.Many2one("ir.model", string="Modelo", ondelete="cascade")
    model_name = fields.Char(related="model_id.model", store=True, index=True)
    menu_id = fields.Many2one("ir.ui.menu", string="Menú", ondelete="cascade")
    view_id = fields.Many2one("ir.ui.view", string="Vista", ondelete="cascade")
    action_id = fields.Many2one("ir.actions.actions", string="Acción", ondelete="cascade")
    xpath = fields.Char(string="Selector XPath")
    domain = fields.Text(default="[]", string="Dominio")
    operation = fields.Selection([
        ("read", "Leer"), ("create", "Crear"), ("write", "Editar"), ("unlink", "Eliminar"),
    ], string="Operación")

    @api.model
    def _effective(self, kinds, model=None):
        profiles = self.env["custom.access.profile"]._effective()
        rules = self.sudo()
        if not profiles:
            return rules.browse()
        criteria = [("profile_id", "in", profiles.ids), ("kind", "in", kinds)]
        if model:
            criteria.append(("model_name", "=", model))
        return rules.search(criteria, order="id")

    def _domain_literal(self):
        self.ensure_one()
        return ast.literal_eval(self.domain or "[]")

    @api.constrains("kind", "model_id", "menu_id", "view_id", "action_id", "xpath", "domain", "operation")
    def _validate_configuration(self):
        from lxml import etree

        for rule in self:
            required = {
                "menu": rule.menu_id,
                "view_hide": rule.view_id,
                "view_readonly": rule.view_id,
                "hide": rule.view_id and rule.xpath,
                "readonly": rule.view_id and rule.xpath,
                "actions": rule.model_id,
                "binding": rule.model_id and rule.action_id,
                "filter": rule.action_id,
                "action_domain": rule.action_id,
                "record_domain": rule.model_id and rule.operation,
                "deny": rule.model_id and rule.operation,
            }
            if not required[rule.kind]:
                raise ValidationError(_("Completa los datos requeridos para el control seleccionado."))
            if rule.kind in {"filter", "action_domain", "record_domain"}:
                try:
                    literal = rule._domain_literal()
                    if not isinstance(literal, list):
                        raise ValueError("Expected a list")
                    domain = Domain(literal)
                    if rule.kind == "record_domain":
                        domain.validate(self.env[rule.model_name])
                    else:
                        if rule.action_id.type != "ir.actions.act_window":
                            raise ValueError("Expected a window action")
                        action = self.env["ir.actions.act_window"].browse(rule.action_id.id)
                        domain.validate(self.env[action.res_model])
                except (ValueError, SyntaxError, TypeError, KeyError) as error:
                    raise ValidationError(_("Dominio inválido: %s", error)) from error
            if rule.kind in {"hide", "readonly"}:
                try:
                    etree.XPath(rule.xpath)
                    if not isinstance(rule.view_id._get_combined_arch().xpath(rule.xpath), list):
                        raise ValueError("Expected an element selector")
                except (etree.XPathError, ValueError) as error:
                    raise ValidationError(_("Selector XPath inválido: %s", error)) from error
            if rule.kind in {"deny", "record_domain"} and rule.model_name.startswith(("custom.access.", "ir.", "res.users", "res.groups", "res.company")):
                raise ValidationError(_("Este modelo técnico no admite restricciones de servidor."))


    @api.model
    def _effective_action_filters(self, action_id):
        return self._effective(["filter"]).filtered(lambda rule: rule.action_id.id == action_id)

