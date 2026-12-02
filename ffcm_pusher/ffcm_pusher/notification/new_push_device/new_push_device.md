Hi {{ frappe.db.get_value("User", doc.device_user, "first_name") or "there" }},

Push notifications from **{{ doc.app_name }}** are now on for this phone.

{{ frappe.db.get_single_value("FFCM Settings", "welcome_message") or "" }}

If this wasn't you, sign out of {{ doc.app_name }} on that phone or turn off push in its settings.