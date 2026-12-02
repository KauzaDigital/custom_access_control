from odoo.addons.web.controllers.home import Home
from odoo.http import request, route


class AccessHome(Home):
    @route()
    def web_load_menus(self, lang=None):
        cookie = request.httprequest.cookies.get("cids", "")
        allowed = set(request.env.user.company_ids.ids)
        companies = [int(value) for value in cookie.split("-") if value.isascii() and value.isdecimal() and len(value) <= 10]
        active = list(dict.fromkeys(company for company in companies if company in allowed))
        if active:
            request.update_context(allowed_company_ids=active)
        return super().web_load_menus(lang=lang)
