import frappe

OLD = "NewDominoConnectDevice"
NEW = "New Push Device"
DOMINO_WELCOME = (
	"Welcome to Domino Connect! We're thrilled to have you onboard. Our mission is to bring Domino into the "
	"mainstream, both live and digital. Thank you for your support!"
)


def execute():
	"""Replace the Domino-only welcome email with the generic one, keeping each site's on/off choice and wording."""
	was_enabled = None
	if frappe.db.exists("Notification", OLD):
		was_enabled = frappe.db.get_value("Notification", OLD, "enabled")
		frappe.delete_doc("Notification", OLD, ignore_permissions=True, force=True)
	if was_enabled is not None and frappe.db.exists("Notification", NEW):
		frappe.db.set_value("Notification", NEW, "enabled", was_enabled)

	settings = frappe.get_single("FFCM Settings")
	if not settings.app_name and "domino101" in frappe.get_installed_apps():
		frappe.db.set_single_value("FFCM Settings", "app_name", "Domino Connect")
		if not settings.welcome_message:
			frappe.db.set_single_value("FFCM Settings", "welcome_message", DOMINO_WELCOME)

	from ffcm_pusher.api import default_app_name

	frappe.db.sql(
		"update `tabFFCM Device` set app_name = %s where ifnull(app_name, '') = ''", default_app_name()
	)
