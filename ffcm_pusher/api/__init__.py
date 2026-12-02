import frappe
from frappe.rate_limiter import rate_limit


def default_app_name():
	"""FFCM Settings' app name, else the site's app name."""
	return (
		frappe.db.get_single_value("FFCM Settings", "app_name")
		or frappe.db.get_single_value("System Settings", "app_name")
		or frappe.get_hooks("app_title", app_name="frappe")[0]
	)


def clean_app_name(app_name=None):
	"""The name the app sent (plain text, 60 chars), else the site default."""
	name = " ".join(frappe.utils.strip_html(app_name or "").split())[:60]
	return name or default_app_name()


@frappe.whitelist()
# Per IP and device token: many phones share one carrier NAT IP.
@rate_limit(key="token", limit=30, seconds=60 * 60)
def register_device(token, app_name=None):
	"""Register this phone for push. app_name: the app registering it (shown in the welcome email)."""
	user = frappe.session.user
	token = (token or "").strip()
	if user == "Guest" or not token or len(token) > 4096:
		frappe.throw("Invalid device token")
	app_name = clean_app_name(app_name)

	# One owner per device: a phone that signs into another account stops receiving the old one's pushes.
	existing = frappe.get_all("FFCM Device", filters={"device_token": token}, fields=["name", "device_user", "app_name"])
	if any(row.device_user == user for row in existing):
		for row in existing:
			if row.device_user != user:
				frappe.delete_doc("FFCM Device", row.name, ignore_permissions=True, force=True)
			elif row.app_name != app_name:
				frappe.db.set_value("FFCM Device", row.name, "app_name", app_name, update_modified=False)
		frappe.db.commit()
		return
	for row in existing:
		frappe.delete_doc("FFCM Device", row.name, ignore_permissions=True, force=True)

	device = frappe.get_doc({"doctype": "FFCM Device", "device_user": user, "device_token": token, "app_name": app_name})
	device.insert(ignore_permissions=True)
	frappe.db.commit()


@frappe.whitelist(methods=["POST"])
def unregister_device(token=None):
	"""Stop push to this device (sign-out or push opt-out). Without a token, every device of the caller."""
	user = frappe.session.user
	if user == "Guest":
		return
	filters = {"device_user": user}
	if token:
		filters["device_token"] = token
	for name in frappe.get_all("FFCM Device", filters=filters, pluck="name"):
		frappe.delete_doc("FFCM Device", name, ignore_permissions=True, force=True)
	frappe.db.commit()
