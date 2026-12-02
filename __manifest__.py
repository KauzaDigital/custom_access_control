{
    "name": "Control de accesos",
    "version": "19.0.1.1.0",
    "category": "Administration",
    "summary": "Perfiles de permisos por usuario y compañía",
    "depends": ["web"],
    "data": ["security/ir.model.access.csv", "views/access_profile.xml"],
    "uninstall_hook": "uninstall_hook",
    "application": True,
    "license": "LGPL-3",
}


