// All values arrive as data, never as markup, so names and notes need no escaping.
#let invoice = json(bytes(sys.inputs.invoice))
#let lines(..values) = values.pos().filter(value => value != "").join("\n")
#let money(value) = [#value #invoice.currency]

#set document(title: "Invoice " + invoice.number, author: invoice.seller.name)
#set page(paper: "a4", margin: (x: 40pt, y: 50pt))
#set text(font: "Inter", size: 10pt)
#set par(leading: 0.6em)

#grid(
  columns: (1fr, 1fr),
  gutter: 20pt,
  [
    *#invoice.seller.name* \
    #lines(
      invoice.seller.address,
      if invoice.seller.tax_id != "" { "Tax ID: " + invoice.seller.tax_id } else { "" },
      invoice.seller.email,
      invoice.phone,
    )
  ],
  align(right)[
    #text(size: 14pt, weight: "bold")[INVOICE] \
    Invoice no.: *#invoice.number* \
    Issue date: #invoice.issue_date \
    Due date: #invoice.due_date \
    Period: #invoice.period_start – #invoice.period_end
  ],
)

#v(20pt)
*Bill to:* \
#lines(
  invoice.buyer.name,
  invoice.buyer.address,
  if invoice.buyer.tax_id != "" { "Tax ID: " + invoice.buyer.tax_id } else { "" },
  invoice.buyer.email,
)

#v(20pt)
#table(
  columns: (auto, 1fr, auto, auto, auto),
  align: (left, left, right, right, right),
  stroke: 0.5pt + gray,
  fill: (_, row) => if row == 0 { rgb("#f7f7f7") },
  table.header([*Date*], [*Description*], [*Qty*], [*Unit price*], [*Amount*]),
  ..invoice.items.map(item => (
    item.date,
    item.description,
    item.quantity,
    money(item.unit_price),
    money(item.amount),
  )).flatten(),
)

#v(10pt)
#align(right, grid(
  columns: 2,
  gutter: 10pt,
  align: (left, right),
  [Subtotal:], money(invoice.subtotal),
  [VAT (#invoice.vat_rate%):], money(invoice.vat_amount),
  [*Total:*], strong(money(invoice.total)),
))

#v(20pt)
#invoice.notes

#if invoice.iban != "" [
  #v(10pt)
  *Payment details:* \
  #lines("IBAN: " + invoice.iban, if invoice.bic != "" { "BIC: " + invoice.bic } else { "" })
]

#v(30pt)
#invoice.footer
