// Row calculation. The same rules as procureawesome/pricing.py, which has the last word on save.
export const PAIRS = {
	disc: ["discount_percentage_up", "discount_amount_up"],
	gst: ["gst_", "gst_amount"],
	adv: ["advance_tax", "advance_tax_amount"],
	sd: ["special_discount", "special_discount_amount"],
};

// field -> [pair key, mode the row switches to when the user types in it]
export const TYPED = {};
for (const [key, [pct, amt]] of Object.entries(PAIRS)) {
	TYPED[pct] = [key, "pct"];
	TYPED[amt] = [key, "amt"];
}

const num = (v) => Number(v) || 0;

export function compute(row, modes, prec, flt = window.flt) {
	const qty = num(row.qty);
	const unit = flt(row.unit_price, prec.unit_price);
	const amount_up = unit * qty;

	const pair = (key, base, from_pct, to_pct) => {
		const [pct_field, amt_field] = PAIRS[key];
		if (modes[key] === "amt") {
			const amt = num(row[amt_field]);
			return [to_pct ? to_pct(amt) : base ? (amt / base) * 100 : 0, amt];
		}
		const pct = num(row[pct_field]);
		return [pct, from_pct ? from_pct(pct) : (base * pct) / 100];
	};

	const [disc_pct, disc_amt] = pair("disc", amount_up);
	const after_disc = amount_up - disc_amt;
	// some suppliers round the GST of one piece and multiply: 10 x 18 / 118 = 1.53, x 810 = 1239.30
	const pieces = num(row.gst_per_piece) ? qty * (num(row.conversion_factor) || 1) : 0;
	const gst = (amount) => (pieces ? flt(amount / pieces, 2) * pieces : amount);

	let gst_pct, gst_amt;
	if (row.tax_on === "MRP") {
		// GST is already inside the M.R.P
		const mrp = num(row.maximum_retail_price) * qty;
		[gst_pct, gst_amt] = pair(
			"gst",
			mrp,
			(pct) => (pct > -100 ? gst((mrp * pct) / (100 + pct)) : 0),
			(amt) => (mrp - amt > 0 ? (amt / (mrp - amt)) * 100 : 0)
		);
	} else {
		[gst_pct, gst_amt] = pair("gst", after_disc, (pct) => gst((after_disc * pct) / 100));
	}

	const [adv_pct, adv_amt] = pair("adv", after_disc + gst_amt);
	const gross = after_disc + gst_amt + adv_amt;
	const sd_base = row.discount_on === "TA" ? gross : row.discount_on === "IA" ? amount_up : after_disc;
	const [sd_pct, sd_amt] = pair("sd", sd_base);

	const rate = qty ? flt((gross - sd_amt) / qty, prec.rate) : 0;
	const last = num(row.last_purchase_rate);
	const selling = num(row.selling_rate);
	const gp = selling ? selling - rate : 0;

	return {
		unit_price: unit,
		amount_up: flt(amount_up, prec.value),
		discount_percentage_up: flt(disc_pct, 6),
		discount_amount_up: flt(disc_amt, prec.value),
		after_discount_amount: flt(after_disc, prec.value),
		gst_: flt(gst_pct, 6),
		gst_amount: flt(gst_amt, prec.tax_amount),
		advance_tax: flt(adv_pct, 6),
		advance_tax_amount: flt(adv_amt, prec.tax_amount),
		special_discount: flt(sd_pct, 6),
		special_discount_amount: flt(sd_amt, prec.value),
		buying_difference: last ? flt(last - rate, 2) : 0,
		gross_profit_amount: flt(gp, 2),
		gross_profit_percentage: rate ? flt((gp / rate) * 100, 2) : 0,
		rate,
		amount: flt(rate * qty, prec.amount),
	};
}

export function recalc(row, prec) {
	row._modes = row._modes || {};
	Object.assign(row, compute(row, row._modes, prec));
}
