from odoo import _
from odoo.addons.web.controllers.action import Action
from odoo.exceptions import AccessError
from odoo.http import request, route


class AccessAction(Action):
    @route()
    def load(self, action_id, context=None):
        action = super().load(action_id, context=context)
        if not action or action.get("type") != "ir.actions.act_window":
            return action

        rules = request.env["custom.access.rule"]._effective(["filter", "action_domain", "view_hide"])
        hidden = set(rules.filtered(lambda rule: rule.kind == "view_hide").view_id.ids)
        if hidden:
            model = request.env[action["res_model"]]
            visible = []
            for view_id, kind in action["views"]:
                effective_id = view_id
                if not effective_id:
                    _, view = model._get_view(view_type=kind)
                    effective_id = view.id
                if effective_id not in hidden:
                    visible.append((view_id, kind))
            if not any(kind != "search" for _, kind in visible):
                raise AccessError(_("No tienes una vista disponible para esta acción."))
            action["views"] = visible

        action_rules = rules.filtered(lambda rule: rule.action_id.id == action["id"])
        if any(rule.kind == "filter" for rule in action_rules):
            original = action.get("context") or {}
            if isinstance(original, dict):
                action["context"] = dict(original, search_default_custom_access_default=1)
            elif original.strip().startswith("{") and original.strip().endswith("}"):
                entries = original.strip()[1:-1].strip().rstrip(",")
                action["context"] = "{%s%s'search_default_custom_access_default': 1}" % (
                    entries, ", " if entries else "",
                )
        for rule in action_rules.filtered(lambda rule: rule.kind == "action_domain"):
            action["domain"] = "(%s) + %r" % (action.get("domain") or "[]", rule._domain_literal())
        return action
