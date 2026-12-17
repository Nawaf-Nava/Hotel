const escapeHtml = value => String(value ?? '').replace(/[&<>"']/g, character => ({
  '&': '&amp;',
  '<': '&lt;',
  '>': '&gt;',
  '"': '&quot;',
  "'": '&#39;',
}[character]));

const money = (value, currency) => {
  const amount = Number(value || 0);
  try {
    return new Intl.NumberFormat('en-GB', {
      style: 'currency',
      currency: currency || 'GBP',
    }).format(Number.isFinite(amount) ? amount : 0);
  } catch {
    return `${currency || 'GBP'} ${(Number.isFinite(amount) ? amount : 0).toFixed(2)}`;
  }
};

export const printInvoice = (invoice, targetWindow) => {
  const printWindow = targetWindow || window.open('', '_blank');
  if (!printWindow || !invoice) return false;

  const currency = invoice.currency || 'GBP';
  const items = Array.isArray(invoice.items) ? invoice.items : [];
  const itemRows = items.map(item => `
    <tr>
      <td>${escapeHtml(item.description || item.item_type || 'Charge')}</td>
      <td class="number">${escapeHtml(item.quantity ?? 1)}</td>
      <td class="number">${money(item.unit_price, currency)}</td>
      <td class="number">${money(item.total_price, currency)}</td>
    </tr>
  `).join('');

  const status = escapeHtml(String(invoice.status || 'issued').replaceAll('_', ' ').toUpperCase());
  const guestName = escapeHtml(invoice.guest_name);
  const guestEmail = escapeHtml(invoice.guest_email);
  const guestAddress = escapeHtml(invoice.guest_address);
  const hotelName = escapeHtml(invoice.hotel_name);
  const hotelAddress = escapeHtml(invoice.hotel_address);
  const invoiceNumber = escapeHtml(invoice.invoice_number);
  const issueDate = escapeHtml(invoice.issued_date || invoice.created_at || '');
  const dueDate = escapeHtml(invoice.due_date || 'Due on receipt');

  printWindow.document.open();
  printWindow.document.write(`<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <title>Invoice ${invoiceNumber}</title>
  <style>
    * { box-sizing: border-box; }
    body { font-family: Arial, sans-serif; color: #222; margin: 0 auto; padding: 36px; max-width: 900px; }
    header { display: flex; justify-content: space-between; gap: 24px; border-bottom: 2px solid #263b66; padding-bottom: 22px; }
    h1 { margin: 0 0 8px; font-size: 30px; letter-spacing: 1px; }
    h2 { margin: 0 0 8px; font-size: 17px; }
    p { margin: 4px 0; color: #555; font-size: 13px; }
    .meta { text-align: right; }
    .meta strong { color: #222; }
    .parties { display: grid; grid-template-columns: 1fr 1fr; gap: 28px; margin: 28px 0; }
    .panel { background: #f6f7fa; border-radius: 8px; padding: 16px; min-height: 105px; }
    .eyebrow { color: #586782; text-transform: uppercase; font-size: 11px; font-weight: 700; letter-spacing: .8px; margin-bottom: 9px; }
    table { width: 100%; border-collapse: collapse; margin-top: 20px; }
    th { background: #f0f2f6; color: #44516a; text-transform: uppercase; font-size: 11px; letter-spacing: .5px; text-align: left; }
    th, td { padding: 12px 10px; border-bottom: 1px solid #e5e7eb; font-size: 13px; }
    .number { text-align: right; white-space: nowrap; }
    .totals { margin: 24px 0 0 auto; width: min(360px, 100%); }
    .total-row { display: flex; justify-content: space-between; padding: 7px 0; font-size: 13px; }
    .grand { border-top: 2px solid #263b66; margin-top: 8px; padding-top: 13px; font-size: 19px; font-weight: 700; }
    .balance { font-weight: 700; color: #263b66; }
    footer { border-top: 1px solid #e5e7eb; margin-top: 45px; padding-top: 16px; color: #777; font-size: 11px; text-align: center; }
    @media print { body { padding: 0; } }
    @media (max-width: 600px) { body { padding: 18px; } header { flex-direction: column; } .meta { text-align: left; } .parties { grid-template-columns: 1fr; } }
  </style>
</head>
<body>
  <header>
    <div><h1>INVOICE</h1><p>Electronic invoice</p></div>
    <div class="meta">
      <p><strong>Invoice No:</strong> ${invoiceNumber}</p>
      <p><strong>Issue date:</strong> ${issueDate}</p>
      <p><strong>Due date:</strong> ${dueDate}</p>
      <p><strong>Status:</strong> ${status}</p>
    </div>
  </header>
  <section class="parties">
    <div class="panel"><div class="eyebrow">Bill to</div><h2>${guestName}</h2><p>${guestEmail}</p><p>${guestAddress}</p></div>
    <div class="panel"><div class="eyebrow">Issued by</div><h2>${hotelName}</h2><p>${hotelAddress}</p></div>
  </section>
  <table>
    <thead><tr><th>Description</th><th class="number">Qty</th><th class="number">Unit price</th><th class="number">Amount</th></tr></thead>
    <tbody>${itemRows || '<tr><td colspan="4">No invoice items</td></tr>'}</tbody>
  </table>
  <section class="totals">
    <div class="total-row"><span>Subtotal</span><strong>${money(invoice.subtotal, currency)}</strong></div>
    ${Number(invoice.discount_amount || 0) > 0 ? `<div class="total-row"><span>Discount</span><strong>-${money(invoice.discount_amount, currency)}</strong></div>` : ''}
    ${Number(invoice.tax_amount || 0) > 0 ? `<div class="total-row"><span>Tax</span><strong>${money(invoice.tax_amount, currency)}</strong></div>` : ''}
    <div class="total-row grand"><span>Total</span><span>${money(invoice.total_amount, currency)}</span></div>
    <div class="total-row"><span>Amount paid</span><strong>${money(invoice.amount_paid, currency)}</strong></div>
    <div class="total-row balance"><span>Balance due</span><span>${money(invoice.balance_due, currency)}</span></div>
    ${Number(invoice.credit_balance || 0) > 0 ? `<div class="total-row balance"><span>Credit balance pending refund</span><span>${money(invoice.credit_balance, currency)}</span></div>` : ''}
  </section>
  <footer>This is a computer-generated electronic invoice. Please retain it for your records.</footer>
</body>
</html>`);
  printWindow.document.close();
  printWindow.focus();
  window.setTimeout(() => printWindow.print(), 250);
  return true;
};
