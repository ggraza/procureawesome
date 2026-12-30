export const PO = "Purchase Order";
export const PR = "Purchase Receipt";
export const PI = "Purchase Invoice";

export const SLUG = { [PO]: "purchase-order", [PR]: "purchase-receipt", [PI]: "purchase-invoice" };
export const FROM_SLUG = Object.fromEntries(Object.entries(SLUG).map(([k, v]) => [v, k]));
export const DATE_FIELD = { [PO]: "transaction_date", [PR]: "posting_date", [PI]: "posting_date" };

// side menu; a doctype without `page` opens the standard list in a new tab, so an unsaved document stays open
export const MENU = [
	{ label: "Purchase", icon: "cart", items: [{ doctype: PO, page: true }, { doctype: PR, page: true }, { doctype: PI, page: true }] },
	{ label: "Items and Prices", icon: "box", items: [{ doctype: "Item" }, { doctype: "Item Group" }, { doctype: "Price List" }, { doctype: "Item Price" }, { doctype: "Brand" }, { doctype: "Manufacturer" }] },
	{ label: "Suppliers", icon: "user", items: [{ doctype: "Supplier" }, { doctype: "Supplier Group" }, { doctype: "Supplier Schedule" }, { doctype: "Supplier Item Mapping", label: "Item Mapping" }] },
	{ label: "Setup", icon: "gear", items: [{ doctype: "Warehouse" }, { doctype: "Procurement Profile" }, { doctype: "ProcureAwesome Settings", label: "White Label" }] },
];

// ---------------------------------------------------------------- list columns
const owner = [
	{ f: "owner", label: "Entry User", w: 140 },
	{ f: "creation", label: "Entry Date", w: 130, type: "datetime" },
];
const head = (no, date_label, date_field) => [
	{ f: "name", label: no, w: 170 },
	{ f: date_field, label: date_label, w: 125, type: "date" },
	{ f: "supplier_name", label: "Vendor Name", w: 230 },
	{ f: "grand_total", label: "Net Total", w: 125, type: "money" },
	{ f: "rounded_total", label: "Rounded Total", w: 130, type: "money" },
	{ f: "status", label: "Status", w: 150, type: "status" },
];
export const LIST_COLUMNS = {
	[PO]: [
		...head("PO NO", "PO Date", "transaction_date"),
		{ f: "schedule_date", label: "Delivery Date", w: 125, type: "date" },
		{ f: "company", label: "Branch", w: 160 },
		{ f: "remarks", label: "Remarks", w: 160 },
		...owner,
	],
	[PR]: [
		...head("Receipt NO", "Receipt Date", "posting_date"),
		{ f: "supplier_delivery_note", label: "Vendor DC No", w: 130 },
		{ f: "set_warehouse", label: "Location", w: 160 },
		{ f: "company", label: "Branch", w: 160 },
		{ f: "remarks", label: "Remarks", w: 160 },
		...owner,
	],
	[PI]: [
		...head("Invoice NO", "Invoice Date", "posting_date"),
		{ f: "bill_no", label: "Vendor Bill No", w: 130 },
		{ f: "update_stock", label: "Update Stock", w: 110, type: "yesno" },
		{ f: "company", label: "Branch", w: 160 },
		{ f: "remarks", label: "Remarks", w: 160 },
		...owner,
	],
};

// ---------------------------------------------------------------- item grid columns
// k: which decimal setting of the profile applies; edit: user can type; price: only with Allow Price Change; sum: total in the footer; profit: hidden by Hide Profit
export const GRID_COLUMNS = [
	{ f: "barcode", label: "Barcode", w: 140, type: "barcode" },
	{ f: "item_name", label: "Product Name", w: 270, type: "name" },
	{ f: "uom", label: "UOM", w: 80, type: "uom" },
	{ f: "qty", label: "Qty", w: 70, type: "num", k: "qty", edit: true, sum: true },
	{ f: "unit_price", label: "Unit Price", w: 90, type: "num", k: "rate", edit: true, price: true },
	{ f: "selling_rate", label: "Sale Rate", w: 80, type: "num", k: "rate", profit: true },
	{ f: "_stock", label: "Sys Qty", w: 95, type: "stock", k: "qty", sum: true },
	{ f: "maximum_retail_price", label: "M.R.P", w: 80, type: "num", k: "rate", edit: true, price: true },
	{ f: "amount_up", label: "Amount", w: 95, type: "num", k: "value", sum: true },
	{ f: "discount_percentage_up", label: "Disc %", w: 70, type: "num", k: "discount_percent", edit: true, price: true },
	{ f: "discount_amount_up", label: "Disc Amt", w: 85, type: "num", k: "value", edit: true, price: true, sum: true },
	{ f: "after_discount_amount", label: "After Disc Amt", w: 95, type: "num", k: "value", sum: true },
	{ f: "tax_on", label: "Tax on", w: 72, type: "select", edit: true, price: true, options: { DA: "DA", MRP: "MRP" },
		help: "DA: GST on the amount after discount. MRP: GST is included in the M.R.P." },
	{ f: "gst_", label: "GST %", w: 70, type: "num", k: "tax_percent", edit: true, price: true },
	{ f: "gst_amount", label: "GST Amt", w: 85, type: "num", k: "tax_amount", edit: true, price: true, sum: true },
	{ f: "advance_tax", label: "Adv Tax %", w: 70, type: "num", k: "tax_percent", edit: true, price: true },
	{ f: "advance_tax_amount", label: "Adv Tax Amt", w: 80, type: "num", k: "tax_amount", edit: true, price: true, sum: true },
	{ f: "discount_on", label: "Disc on", w: 68, type: "select", edit: true, price: true, options: { GA: "GA", TA: "TA", IA: "IA" },
		help: "Special discount on: GA amount after discount, TA amount with taxes, IA amount before discount" },
	{ f: "special_discount", label: "Special Disc %", w: 75, type: "num", k: "discount_percent", edit: true, price: true },
	{ f: "special_discount_amount", label: "Special Disc Amt", w: 85, type: "num", k: "value", edit: true, price: true, sum: true },
	{ f: "_gross", label: "Gross Amt", w: 95, type: "gross", k: "value", sum: true },
	{ f: "amount", label: "Net Amount", w: 100, type: "num", k: "value", sum: true, strong: true },
	{ f: "rate", label: "Net TP", w: 85, type: "num", k: "rate", strong: true },
	{ f: "last_purchase_rate", label: "Last TP", w: 80, type: "num", k: "rate" },
	{ f: "supplier_last_buying_rate", label: "V Last TP", w: 80, type: "num", k: "rate" },
	{ f: "buying_difference", label: "TP Diff", w: 75, type: "num", k: "rate", signed: true },
	{ f: "gross_profit_percentage", label: "GP %", w: 65, type: "num", k: "discount_percent", profit: true, signed: true },
	{ f: "gross_profit_amount", label: "GP Amt", w: 75, type: "num", k: "rate", profit: true, signed: true },
	{ f: "warehouse", label: "Location", w: 160, type: "warehouse", hidden: true },
];
