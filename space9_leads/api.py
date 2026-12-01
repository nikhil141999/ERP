import re

import frappe
from frappe import _
from frappe.rate_limiter import rate_limit

COURSES = [
	"Job Ready Programs",
	"Cloud & DevOps",
	"AI & Data Science",
	"Cyber Security",
	"Networking & Infrastructure",
	"IT Infrastructure & Support",
	"Software Development",
	"CRM & Enterprise Platforms",
	"Project Management",
	"Software Testing",
	"ServiceNow",
]
COUNTRY_CODES = ["+91", "+1", "+44", "+971", "+61"]
SOURCES = ["Home Section", "Popup"]
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=5, seconds=600)
def submit_demo_request(
	full_name=None,
	email=None,
	country_code="+91",
	phone=None,
	course_interest=None,
	source="Home Section",
	website=None,
):
	"""Save a demo request from the website.

	200 -> {"status": "created", "id": "DR-00001"}
	409 -> email already registered
	417 -> invalid input
	429 -> too many requests from this IP (5 per 10 minutes)
	"""
	# Honeypot: real users never fill the hidden "website" field.
	if website:
		return {"status": "created"}

	full_name = (full_name or "").strip()
	email = (email or "").strip().lower()
	country_code = (country_code or "+91").strip()
	phone = re.sub(r"\D", "", phone or "")

	if len(full_name) < 2 or len(full_name) > 140:
		frappe.throw(_("Please enter your full name."))
	if not EMAIL_RE.match(email) or len(email) > 140:
		frappe.throw(_("Please enter a valid email address."))
	if country_code not in COUNTRY_CODES:
		frappe.throw(_("Please select a valid country code."))
	if country_code == "+91" and len(phone) != 10:
		frappe.throw(_("Please enter a valid 10-digit mobile number."))
	if not 7 <= len(phone) <= 15:
		frappe.throw(_("Please enter a valid phone number."))
	if course_interest not in COURSES:
		frappe.throw(_("Please select a course category."))
	if source not in SOURCES:
		source = "Home Section"

	if frappe.db.exists("Demo Request", {"email": email}):
		frappe.throw(
			_("This email is already registered. Our team will contact you soon."),
			frappe.DuplicateEntryError,
		)

	doc = frappe.get_doc(
		{
			"doctype": "Demo Request",
			"full_name": full_name,
			"email": email,
			"country_code": country_code,
			"phone": phone,
			"course_interest": course_interest,
			"source": source,
			"status": "New",
		}
	).insert(ignore_permissions=True)

	return {"status": "created", "id": doc.name}
