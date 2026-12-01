"""Push Demo Request records to a Google Sheet (one row per lead).

Config (site_config.json):
    space9_sheet_id       Google Sheet ID (required, sync is off without it)
    space9_sheet_tab      worksheet name, default "Leads"
    space9_sheet_key_file path to the service-account JSON key,
                          default <site>/private/space9-sheets-key.json

Flow:
    on_update  -> mark unsynced, queue a background job (after commit)
    job        -> add the row, or update it if the ID is already in the sheet
    every 15 m -> retry anything still unsynced (e.g. Google was down)
"""

import frappe

HEADERS = [
	"Created On",
	"ID",
	"Full Name",
	"Email",
	"Country Code",
	"Phone",
	"Course Interest",
	"Source",
	"Status",
]
ID_COLUMN = 2  # column B
LAST_COLUMN = "I"
RETRY_BATCH = 20  # stays well under the 60 writes/minute per-user quota


def is_enabled():
	return bool(frappe.conf.get("space9_sheet_id"))


def on_demo_request_update(doc, method=None):
	"""doc_events hook: queue a sync whenever a Demo Request is created or changed."""
	if not is_enabled():
		return
	if doc.synced_to_sheet:
		frappe.db.set_value("Demo Request", doc.name, "synced_to_sheet", 0, update_modified=False)
	frappe.enqueue(
		"space9_leads.sheet_sync.sync_one",
		queue="short",
		name=doc.name,
		job_id=f"space9_sheet_sync::{doc.name}",
		deduplicate=True,
		enqueue_after_commit=True,
	)


def sync_one(name):
	"""Background job: push one record."""
	if not is_enabled():
		return
	try:
		sheet = _open_sheet()
		_upsert(sheet, name, sheet.col_values(ID_COLUMN))
	except Exception:
		frappe.log_error(title=f"Google Sheet sync failed: {name}")


def retry_unsynced():
	"""Scheduler job: push records that are still not synced."""
	if not is_enabled():
		return
	names = frappe.get_all(
		"Demo Request",
		filters={"synced_to_sheet": 0},
		pluck="name",
		order_by="creation asc",
		limit=RETRY_BATCH,
	)
	if not names:
		return
	try:
		sheet = _open_sheet()
		ids = sheet.col_values(ID_COLUMN)
	except Exception:
		frappe.log_error(title="Google Sheet sync: cannot open sheet")
		return
	for name in names:
		try:
			_upsert(sheet, name, ids)
		except Exception:
			frappe.log_error(title=f"Google Sheet sync failed: {name}")


def _open_sheet():
	import gspread

	key_file = frappe.conf.get("space9_sheet_key_file") or frappe.get_site_path(
		"private", "space9-sheets-key.json"
	)
	client = gspread.service_account(filename=key_file)
	sheet = client.open_by_key(frappe.conf.get("space9_sheet_id")).worksheet(
		frappe.conf.get("space9_sheet_tab") or "Leads"
	)
	if not sheet.row_values(1):
		sheet.update(range_name=f"A1:{LAST_COLUMN}1", values=[HEADERS])
	return sheet


def _row(doc):
	return [
		str(doc.creation)[:19],
		doc.name,
		doc.full_name or "",
		doc.email or "",
		doc.country_code or "",
		doc.phone or "",
		doc.course_interest or "",
		doc.source or "",
		doc.status or "",
	]


def _upsert(sheet, name, ids):
	"""Update the row with this ID if present, otherwise append a new row."""
	if not frappe.db.exists("Demo Request", name):
		return
	doc = frappe.get_doc("Demo Request", name)
	row = _row(doc)
	if name in ids:
		r = ids.index(name) + 1
		sheet.update(range_name=f"A{r}:{LAST_COLUMN}{r}", values=[row], value_input_option="RAW")
	else:
		sheet.append_row(row, value_input_option="RAW", table_range="A1")
		ids.append(name)
	# Only mark synced if nobody changed the record while we were writing.
	if frappe.db.get_value("Demo Request", name, "modified") == doc.modified:
		frappe.db.set_value("Demo Request", name, "synced_to_sheet", 1, update_modified=False)
		frappe.db.commit()
