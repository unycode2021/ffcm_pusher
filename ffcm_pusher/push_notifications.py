import re
import os
import json
import frappe
from frappe import enqueue
import firebase_admin
from firebase_admin import credentials
from firebase_admin import messaging

frappe.utils.logger.set_log_level("DEBUG")
fcm_log = frappe.logger("ffcm_pusher", allow_site=False, file_count=10)

def initialize_firebase_pusher(doc, event, silent=False):
    ffcm_settings = frappe.get_doc("FFCM Settings")
    if not ffcm_settings.google_auth_file:
        frappe.throw("Google Auth File is not set")

    # cred_path = os.path.join(frappe.get_site_path(), ffcm_settings.google_auth_file)
    site_path = os.path.abspath(frappe.get_site_path())
    cred_path = os.path.join(site_path, ffcm_settings.google_auth_file[1:])

    app = init_fcm(
        ffcm_settings.project_id,
        cred_path
    )
    
    if not silent:
        if not app:
            frappe.throw("Firebase-admin SDK App not initialized.")
        frappe.msgprint("Firebase-admin SDK App initialized. You can now send push notifications.")
    return app


def init_fcm(project_id, cred_path):
    app = None
    # Initialize Firebase Admin SDK if not already initialized
    if not firebase_admin._apps:
        fcm_log.debug("Initializing Firebase Admin.")
        try:
            cred = credentials.Certificate(cred_path)
            app = firebase_admin.initialize_app(cred, {"projectId": project_id})
        except Exception as e:
            fcm_log.debug("Error initializing Firebase Admin: {}".format(e))
            frappe.throw("Error initializing Firebase Admin: {}".format(e))
    return app

def user_id(doc):
    devices = frappe.get_all(
        "FFCM Device", filters={"device_user": doc.for_user}, fields="*"
    )
    return devices


# Firebase answers these when a phone's token is no longer usable (app uninstalled or reinstalled, token rotated,
# or a token from another Firebase project). Such a device will never receive anything again, so it is removed.
GONE_ERRORS = (messaging.UnregisteredError, messaging.SenderIdMismatchError)


def send_push_notification(doc, event):
    """Push to every registered phone of doc.for_user, each on its own: one dead phone must not stop the others.

    Returns how many phones Firebase accepted it for.
    """
    sent = 0
    for device in user_id(doc):
        fcm_log.debug(f"Sending notification for {device.device_user} to device {device.name}")
        try:
            if process_notification(device.device_token, doc, device=device.name):
                sent += 1
        except Exception:
            frappe.log_error(frappe.get_traceback(), f"FFCM push to {device.device_user} ({device.name})")
    fcm_log.debug(f"{doc.name}: sent to {sent} of the user's phones")
    return sent


def convert_message(message):
    CLEANR = re.compile("<.*?>")
    cleanmessage = re.sub(CLEANR, "", message)
    return cleanmessage


def replaces_older(data):
    """With a "tag" in its data, a notification takes the place of the last one with that tag."""
    tag = str((data or {}).get("tag") or "")
    if not tag:
        return {}
    return {
        "android": messaging.AndroidConfig(notification=messaging.AndroidNotification(tag=tag)),
        # Apple allows 64 bytes.
        "apns": messaging.APNSConfig(
            headers={"apns-collapse-id": tag.encode()[:64].decode(errors="ignore")},
            payload=messaging.APNSPayload(aps=messaging.Aps()),
        ),
    }


def process_notification(token, doc, device=None):
    """Send doc to one token. True when Firebase accepted it; False when it didn't (logged, and a gone device
    is removed). Never raises for a Firebase error, so a caller looping over phones keeps going."""
    initialize_firebase_pusher(doc, None, True)
    body = ""
    data = doc.data and doc.data["1"] or None
    if doc.message:
        body = convert_message(doc.message)

    title = convert_message(doc.title)
    message = messaging.Message(
        notification=messaging.Notification(title=title, body=body), token=token, data=data,
        **replaces_older(data)
    )

    try:
        response = messaging.send(message, dry_run=doc.dry_run)
    except GONE_ERRORS as e:
        fcm_log.debug(f"Device {device or token[:12]} is gone ({type(e).__name__}); removing it")
        _remove_device(token, device)
        return False
    except Exception as e:
        if "registration token" in str(e).lower() and "not a valid" in str(e).lower():
            fcm_log.debug(f"Device {device or token[:12]} has a malformed token; removing it")
            _remove_device(token, device)
            return False
        fcm_log.debug(f"Push to device {device or token[:12]} failed: {type(e).__name__}: {e}")
        frappe.log_error(frappe.get_traceback(), "FFCM push failed")
        return False

    fcm_log.debug(f"Sent to device {device or token[:12]}: {response}")
    frappe.msgprint(f"Successfully sent message: {response}")
    return True


def _remove_device(token, device=None):
    names = [device] if device else frappe.get_all("FFCM Device", filters={"device_token": token}, pluck="name")
    for name in names:
        if frappe.db.exists("FFCM Device", name):
            frappe.delete_doc("FFCM Device", name, ignore_permissions=True, force=True)
