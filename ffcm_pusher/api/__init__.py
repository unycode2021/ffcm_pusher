import frappe
from frappe.rate_limiter import rate_limit


@frappe.whitelist()
# Per IP and device token: many phones share one carrier NAT IP.
@rate_limit(key="token", limit=30, seconds=60 * 60)
def register_device(token):
	user = frappe.session.user
	token = (token or "").strip()
	if user == "Guest" or not token or len(token) > 4096:
		frappe.throw("Invalid device token")

	# One owner per device: a phone that signs into another account stops receiving the old one's pushes.
	existing = frappe.get_all("FFCM Device", filters={"device_token": token}, fields=["name", "device_user"])
	if any(row.device_user == user for row in existing):
		for row in existing:
			if row.device_user != user:
				frappe.delete_doc("FFCM Device", row.name, ignore_permissions=True, force=True)
		frappe.db.commit()
		return
	for row in existing:
		frappe.delete_doc("FFCM Device", row.name, ignore_permissions=True, force=True)

	device = frappe.get_doc({"doctype": "FFCM Device", "device_user": user, "device_token": token})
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
