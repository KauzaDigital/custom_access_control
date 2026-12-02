from lxml import etree

from odoo import _, api, models
from odoo.exceptions import AccessError
from odoo.fields import Domain


class Base(models.AbstractModel):
    _inherit = "base"

    @api.model
    def get_views(self, views, options=None):
        hidden = self.env["custom.access.rule"]._effective(["view_hide"]).view_id
        if not hidden:
            return super().get_views(views, options=options)
        visible = []
        for view_id, view_type in views:
            if not view_id:
                _, view = self._get_view(view_id, view_type, **(options or {}))
                view_id = view.id
            if view_id not in hidden.ids:
                visible.append((view_id, view_type))
        if not any(view_type != "search" for _, view_type in visible) and any(
            view_type != "search" for _, view_type in views
        ):
            raise AccessError(_("No tienes una vista disponible para esta acción."))
        return super().get_views(visible, options=options)

    @api.model
    def get_view(self, view_id=None, view_type="form", **options):
        result = super().get_view(view_id, view_type, **options)
        rules = self.env["custom.access.rule"]._effective(
            ["view_hide", "view_readonly", "hide", "readonly"]
        ).filtered(lambda rule: rule.view_id.id == result["id"])
        filters = self.env["custom.access.rule"]._effective_action_filters(options.get("action_id")) if view_type == "search" else rules.browse()
        if not rules and not filters:
            return result
        if any(rule.kind == "view_hide" for rule in rules):
            raise AccessError(_("Esta vista está oculta para tu perfil."))
        root = etree.fromstring(result["arch"])
        for rule in rules:
            if rule.kind == "view_readonly":
                for attr in ("create", "edit", "delete", "duplicate", "import"):
                    root.set(attr, "false")
            else:
                for node in root.xpath(rule.xpath):
                    if not isinstance(node, etree._Element) or node is root:
                        continue
                    if rule.kind == "hide":
                        column = root.tag == "list" and node.getparent() is root
                        node.set("column_invisible" if column else "invisible", "True")
                    elif node.tag == "field":
                        node.set("readonly", "True")
        if filters:
            domain = Domain.AND(Domain(rule._domain_literal()) for rule in filters)
            etree.SubElement(root, "separator")
            etree.SubElement(root, "filter", name="custom_access_default", string=_("Filtro del perfil"),
                             domain=repr(list(domain)))
        result["arch"] = etree.tostring(root, encoding="unicode")
        return result


class Menu(models.Model):
    _inherit = "ir.ui.menu"


    @api.model
    def load_menus(self, debug):
        menus = super().load_menus(debug)
        hidden = set(self.env["custom.access.rule"]._effective(["menu"]).menu_id.ids)
        if not hidden:
            return menus

        def prune(menu_id, result):
            if menu_id in hidden:
                return False
            entry = dict(menus[menu_id])
            entry["children"] = [child for child in entry["children"] if prune(child, result)]
            result[menu_id] = entry
            return True

        visible = {}
        prune("root", visible)
        return visible

    @api.model
    def load_menus_root(self):
        result = super().load_menus_root()
        visible = set(self.load_menus(False)["root"]["children"])
        return dict(result, children=[item for item in result["children"] if item["id"] in visible],
                    all_menu_ids=[menu for menu in result["all_menu_ids"] if menu in visible])


class Actions(models.Model):
    _inherit = "ir.actions.actions"

    @api.model
    def get_bindings(self, model_name):
        bindings = super().get_bindings(model_name)
        rules = self.env["custom.access.rule"]._effective(["actions", "binding"], model_name)
        hidden = set(rules.action_id.ids)
        hide_actions = any(rule.kind == "actions" for rule in rules)
        return {
            kind: [item for item in items if item["id"] not in hidden]
            for kind, items in bindings.items() if not (kind == "action" and hide_actions)
        }


class ModelAccess(models.Model):
    _inherit = "ir.model.access"

    @api.model
    def check(self, model, mode="read", raise_exception=True):
        allowed = super().check(model, mode=mode, raise_exception=raise_exception)
        if allowed and not self.env.su and not model.startswith(("custom.access.", "ir.", "res.users", "res.groups", "res.company")):
            denied = self.env["custom.access.rule"]._effective(["deny"], model)
            if any(rule.operation == mode for rule in denied):
                if raise_exception:
                    raise AccessError(_("Tu perfil bloquea esta operación en %s.", model))
                return False
        return allowed


class RecordRule(models.Model):
    _inherit = "ir.rule"

    @api.model
    def _compute_domain(self, model_name, mode="read"):
        native = super()._compute_domain(model_name, mode)
        if self.env.su or model_name.startswith(("custom.access.", "ir.", "res.users", "res.groups", "res.company")):
            return native
        rules = self.env["custom.access.rule"]._effective(["record_domain"], model_name)
        return Domain.AND([native, *(Domain(rule._domain_literal()) for rule in rules if rule.operation == mode)])




class Filters(models.Model):
    _inherit = "ir.filters"

    @api.model
    def get_filters(self, model, action_id=None, embedded_action_id=None, embedded_parent_res_id=None):
        filters = super().get_filters(model, action_id, embedded_action_id, embedded_parent_res_id)
        if self.env["custom.access.rule"]._effective_action_filters(action_id):
            return [dict(favorite, is_default=False) for favorite in filters]
        return filters
