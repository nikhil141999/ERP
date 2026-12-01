import re

import frappe
from frappe import _
from frappe.model.document import Document


class DemoRequest(Document):
	def validate(self):
		self.full_name = (self.full_name or "").strip()
		self.email = (self.email or "").strip().lower()
		self.phone = re.sub(r"\D", "", self.phone or "")

		if frappe.db.exists("Demo Request", {"email": self.email, "name": ["!=", self.name]}):
			frappe.throw(
				_("This email is already registered. Our team will contact you soon."),
				frappe.DuplicateEntryError,
			)
