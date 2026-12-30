# ProcureAwesome

One fast purchasing screen for ERPNext v16, the way POS Awesome is for sales. Purchase Order, Purchase Receipt and
Purchase Invoice share the same layout, and a **Procurement Profile** decides who may do what.

## Update

```bash
cd ~/frappe-bench/apps/procureawesome && git pull
cd ~/frappe-bench
bench --site <site> migrate
bench build --app procureawesome
bench restart
```

## Install

```bash
cd ~/frappe-bench
bench get-app https://github.com/ggraza/procureawesome --branch version-16
bench --site <site> install-app procureawesome
bench build --app procureawesome
bench --site <site> clear-cache
bench restart
```

Back up the site first (`bench --site <site> backup --with-files`) and try it on a copy before the live site.

Then:
1. Create a **Procurement Profile**. Add the users under **Users**; nobody else can open the screen, System Managers included
   (only Administrator sees every profile).
2. Open **ProcureAwesome** from the apps screen, or go to `/desk/procure-awesome`.

Only System Manager and Purchase Master Manager can edit a profile. Do not give buyers either role.

## Procurement Profile

| Setting | Effect |
|---|---|
| Allowed Companies | Empty = only the default company |
| Allowed Warehouses | Empty = all warehouses of those companies. A group allows everything under it. Tick one default per company |
| Allowed Item Groups | Empty = all. A parent group allows everything under it |
| **Bypass Purchase Receipt** | **On:** Order → Purchase Invoice with Update Stock. **Off:** Order → Purchase Receipt → Purchase Invoice without Update Stock |
| Allow Purchase Receipt / Invoice without ... | Direct documents, without a Purchase Order |
| Show Suppliers Scheduled for Today | The strip above the documents and the card on the dashboard |
| Row Colours (Look tab) | Item name and row colour when the TP is higher than Last TP, and when GP is minus or below a GP % you set |
| Show Scan Barcode above the Items | A box where every scan adds the item at once |
| Show Item Group Loader above the Items | Choosing a group puts its items (and those of the groups under it) in the table |
| Quantity of Items Loaded by Group | 0 = typed by the user; rows left empty are not saved |
| Ask Where to Get Items From on New | New receipt or invoice asks first: Purchase Order, Purchase Receipt or empty |
| Allow Submit / Cancel / Delete Draft | On top of the role permissions |
| Allow Price, Discount and Tax Change | Off: prices come from the source document, last purchase or price list |
| Hide Sale Rate and Profit Columns | On the screen and in the app's print formats. The values stay correct in the database |
| **Allow GST per Piece** | Shows the GST per Piece switch on the screen. See Calculation |
| **Update Item Prices on Submit** | Receipts and invoices write Sale Rate and M.R.P to the price lists. See below |
| **Post Order Discount to an Account** | Order Disc goes to the taxes table instead of Additional Discount. See below |
| **Post GST / FED Amount to an Account** | Per company, through the taxes table. See below |
| **Cost Center** | For the discount, GST and FED rows. Blank = default of the company |
| **Decimals** | Qty, Rate, Value, Tax Amount, Tax % and Discount %. See below |
| Price lists | Unit Price, Sale Rate and M.R.P |
| Last Purchase Prices win over Price Lists | Unit Price and M.R.P come from the last purchase. Sale Rate always comes from the Sale Price List when it has a price, converted to the UOM of the row |

The server checks all of this on every call. The profile governs this screen only: a user who also has rights to the standard
ERPNext forms can still use those, so limit them with role and user permissions if needed.

## Supplier schedule and item mapping

- **Supplier Schedule:** supplier, company, optional warehouse, and the weekdays on which to order. Suppliers of today are shown above
  orders, receipts and invoices and on the dashboard: green = a Purchase Order dated today is submitted, orange = it is a draft,
  red cross = none. Cancelled orders do not count. With a warehouse, only an order for that warehouse counts.
- **Supplier Item Mapping:** the items of a supplier per company, and optionally per warehouse, cost center and branch. A mapping of the
  warehouse goes before one of the whole company. *Get Items from Past Purchases* fills it. On a document, **Vendor Products** and
  Product help offer these items first. Cost center and branch are written on rows that have none (branch only where it is an
  Accounting Dimension). Items that are not mapped can still be bought.

## Look, white label and guide

- **Theme, template, sidebar and navbar:** 23 themes, 4 templates (Modern, Classic, Compact, Flat), 6 sidebar and 4 navbar styles.
  The defaults are on the Procurement Profile, tab **Look**. Users choose their own under **My Settings**, unless
  *Users may choose their own look* is off. Their choice is kept in *Procurement User Preference* and follows them to other devices.
- **Columns of the items table and the three lists:** users drag headings to move columns, drag the edge for the width, and hide columns or make
  them sticky (they stay at the left while the table scrolls) with the button *Arrange columns*.
  It is saved per user on the server. The layouts of a profile are the tables under **Columns** on its Look tab; whoever may edit the profile can
  also set them from the screen (*Arrange columns* > *Save for the profile*). *Users may arrange their own columns* off = everybody gets the profile's.
- **Procurement Theme Log** records every change: user, profile, setting, old value, new value, time.
- **My Settings** (click the picture at the top right): name, picture, mobile number, password, language, theme, template and menus,
  top bar and buttons, keyboard shortcuts. It only ever changes the account of the signed-in user.
- **White label:** *ProcureAwesome Settings* has the brand prefix, name, logo and logo width. They replace ProcureAwesome in the menu,
  the browser tab and on the apps screen after a reload.
- **Guide:** in the menu of the screen, and on the **Help** tab of Procurement Profile and ProcureAwesome Settings. All three come from
  `templates/includes/guide.html`.

## Keys

| Key | Action |
|---|---|
| Enter in Barcode | Load the product, go to Qty |
| Enter in the top row | Next field; on the last field the row is added |
| Ctrl+Enter or + | Add the row at once |
| Enter in a lower row | Same column, next row |
| F4 | Product help. Enter selects and goes to Qty, Enter again goes back to search, Ctrl+Enter adds all selected |
| Ctrl+S | Save |

Product help can be filtered by item group and by the box under each heading (Stock takes 5, >5, <=0). Click a heading to sort by it;
the sorting is remembered.

Scanning a product again at the same price adds to its row.

## Calculation

```
Amount        = Unit Price x Qty
Disc Amt      = Amount x Disc %                 type either one, the other follows (also for GST, Adv Tax, Special Disc)
After Disc    = Amount - Disc Amt
GST Amt       = After Disc x GST %              Tax on DA
              = M.R.P x Qty x GST / (100+GST)   Tax on MRP
Adv Tax Amt   = (After Disc + GST) x Adv Tax %
Special Disc  = % of: GA After Disc, TA After Disc + GST + Adv Tax, IA Amount
Net TP (rate) = (After Disc + GST + Adv Tax - Special Disc) / Qty
```

**GST per Piece** (switch on the screen, when the profile allows it) is for suppliers who round the GST of one piece:

```
GST of a piece = round(M.R.P / pieces per UOM x GST / (100+GST), 2)     Tax on MRP
               = round(After Disc / pieces x GST %, 2)                  Tax on DA
GST Amt        = GST of a piece x Qty x pieces per UOM
```

A new document takes the switch from the last document of the same supplier. Documents made from an order or receipt keep it.
**Apply Tax / Discount** above the items sets Tax on, GST %, Special Disc and Adv Tax % on all rows at once.

It is the calculation of the earlier Purchase Order client script, with two differences: percentages keep 6 decimals instead
of 2, and TP Diff / GP stay 0 when there is no last purchase or no sale rate. GST and advance tax are part of the rate and are
not posted to a tax account.

## Decimals

| Setting | Applies to |
|---|---|
| Qty | Qty, Sys Qty, stock |
| Rate | Unit Price, Sale Rate, M.R.P, Net TP, Last TP, V Last TP, TP Diff, GP Amt |
| Value | Amount, Disc Amt, After Disc Amt, Special Disc Amt, Gross Amt, Net Amount, all totals |
| Tax Amount | GST Amt, Adv Tax Amt |
| Tax % | GST %, Adv Tax % |
| Discount % | Disc %, Special Disc %, Order Disc %, GP % |

- They set what is shown, what can be typed, and how rates are rounded in the calculation. Blank leaves it to ERPNext.
- A typed value with too many decimals is rounded, and the screen says so.
- ERPNext never keeps more decimals than its own field precision. When a profile asks for more, saving it as System Manager
  offers to raise the ERPNext fields. That affects the standard forms and prints too. Nothing is ever lowered.
- The rate is rounded before it is multiplied by the quantity, so few Rate decimals can shift a large order by some rupees.
  Use 4 to 6 to match supplier bills closely.
- Net Amount and the document total are posted with the decimals of the currency. Value changes how they look, not what is
  posted. With 0 or 1, amounts are still calculated with 2.
- A receipt or invoice made from another document keeps the Rate decimals of that document, so the two always agree.

## Update Item Prices on Submit

When a Purchase Receipt or Purchase Invoice is submitted, its Sale Rate goes to the Sale Price List and its M.R.P to the MRP
Price List:

- An Item Price dated today is updated. If there is none, a new one is created, valid from today; the old one stays as history.
- Nothing is written when the price is the same, when the rate is 0, or for a Purchase Order or a return.
- A price that somebody changed after the purchase was entered is newer, so it is kept and the user is told. This stops a
  late invoice from bringing an old price back.
- Bought by the carton but priced by the piece: the piece price is updated (carton rate / pieces).
- Sale Rate becomes editable on the screen, if the profile allows price changes. New rows take Sale Rate and M.R.P from the
  price lists first, even with "Last Purchase Prices win".
- Buyers need no permission on Item Price; this setting gives it for these two lists. Cancelling does not bring old prices back.
- It works for every document that carries the profile, also when it is submitted on the standard form. Switch off older
  Server Scripts that do the same.

## Order discount through the taxes table

With **Post Order Discount to an Account** on, Order Disc % / Amt is saved as one row in Purchase Taxes and Charges:
category *Total*, *Deduct*, type *Actual*, on the **Order Discount Account** (for example 4201 - Discount on Purchase).
`discount_amount` and `additional_discount_percentage` stay 0.

- The invoice credits that account and the supplier is owed the net amount. Item net rates and the stock value stay before
  the order discount, so the discount shows as income and not as a lower cost.
- Order Disc % is turned into a fixed amount when you save. Change it again if you add rows later.
- When an order is received or billed in parts, the first document gets the whole remaining discount, and you can lower it.
  The next one gets what is left. ERPNext itself would copy the full amount to each part.
- The cost center is the one on the profile, or the default of the company.
- Orders saved before the setting was switched on or off carry on with the new setting; the discount is not lost or doubled.
- For several companies, set the account per company in Allowed Companies.

## GST and FED through the taxes table

With **Post GST Amount** / **Post FED Amount to an Account** on, each gets a row in Purchase Taxes and Charges: category
*Total*, *Add*, *included in print rate*, on the account and cost center of the company. FED is the Adv Tax Amt column.

- The rate already contains GST and FED, so the document total and what the supplier is owed do not change.
- The charge type is **On Net Total**, not Actual: ERPNext refuses an Actual charge that is included in the item rate. Every
  item carries its own exact rate, so the row shows the GST Amount of the screen, also with mixed GST %, tax on M.R.P and
  special discount. The Rate column of the tax row is only the average.
- The tax leaves the item cost: stock value, valuation rate and cost of goods sold are lower by GST and FED.
- With perpetual inventory an invoice splits the taxes the way its receipt did, whatever the setting is now. Otherwise Stock
  Received But Not Billed would keep a balance. Receipts made before and after the switch need separate invoices.
- The three accounts must differ, and must not also be in the tax template of the document.
- An order discount saved as ERPNext Additional Discount lowers GST in proportion. Post the discount to an account to keep
  the GST amount as it is on the bill.

## Print formats

`fixtures/print_format.json` has 18 formats: 6 for Purchase Order (*PO - ...*) and the same 6 for Purchase Receipt (*GRN - ...*)
and Purchase Invoice (*PI - ...*). **Print** opens a preview where the format can be switched and columns hidden; both stay off the
paper. The one that opens first is chosen on the Procurement Profile; blank = Default.

- To change one, **duplicate it** in the Print Format list, set the copy's Module to ProcureAwesome (so it shows in the switch)
  and edit the copy. The originals are written again on every migrate. A format is only a list of columns (`key` or `key:Label`),
  totals and signatures; the keys are in `procureawesome/printing.py`.
- Company phone, fax, email and Tax ID come from Company, the address from its billing or default address. Vendor details come from the
  document, or from Supplier. The ERPNext letter head is not printed on these formats.
- **Share as PNG** makes a picture of the preview (chosen format, without hidden columns) and opens the share menu of the device. Browsers allow
  that only over **https**; elsewhere the picture can be copied or downloaded. *Allow Share as PNG* on the profile switches the button off.
- Decimals follow the Procurement Profile. Hide Sale Rate and Profit hides those columns here too.
- Order Disc, Other Taxes and Rounding lines appear only when there is something to show, so the lines always add up.
- An invoice that updates stock is titled GOODS RECEIVED NOTE, one that does not PURCHASE INVOICE.
- Default has 32 columns on A4 landscape. Hide some in the preview if amounts run into millions.

## Custom fields

All fields of the three documents, their items and the taxes table are in `fixtures/custom_field/custom_field.json`. Installing and
migrating add **only the ones that do not exist yet**; existing ones are used as they are. The file is in a sub-folder on purpose:
Frappe deletes and re-creates every record of a json directly in `fixtures/` on each migrate, which would also delete the decimals set on
these fields and stop the migrate when ERPNext has got a field of the same name. Do not move it up.

## Not included

Returns, batch and serial number entry, rejected quantity and landed costs: use the standard forms.

## Tests

```bash
bench --site <test site> set-config allow_tests 1
bench --site <test site> run-tests --app procureawesome
```

### Contributing

This app uses `pre-commit` for code formatting and linting. Please [install pre-commit](https://pre-commit.com/#installation) and enable it for this repository:

```bash
cd apps/procureawesome
pre-commit install
```

Pre-commit is configured to use the following tools for checking and formatting your code:

- ruff
- eslint
- prettier
- pyupgrade
### CI

This app can use GitHub Actions for CI. The following workflows are configured:

- CI: Installs this app and runs unit tests on every push to `develop` branch.
- Linters: Runs [Frappe Semgrep Rules](https://github.com/frappe/semgrep-rules) and [pip-audit](https://pypi.org/project/pip-audit/) on every pull request.


### License

gpl-3.0
