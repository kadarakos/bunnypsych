/** Pre-filled invoice emails. A mailto link cannot carry attachments, so the PDF is added by hand. */

import type { Invoice, MailSettings } from "./models";

export interface MailDraft {
  to: string;
  subject: string;
  body: string;
  url: string;
}

function fill(template: string, values: Record<string, string>): string {
  return template.replace(/\{(\w+)\}/g, (placeholder, name: string) => values[name] ?? placeholder);
}

export function draftMail(invoice: Invoice, settings: MailSettings): MailDraft {
  const values = {
    number: invoice.number ?? "",
    practice_name: invoice.seller.name,
    client_name: invoice.buyer.name,
    period_start: invoice.period_start,
    period_end: invoice.period_end,
    total: invoice.total,
    currency: invoice.currency,
    due_date: invoice.due_date,
  };
  const to = invoice.buyer.email;
  const subject = fill(settings.subject_template, values).replace(/\s+/g, " ");
  const body = fill(settings.body_template, values);
  const query = `subject=${encodeURIComponent(subject)}&body=${encodeURIComponent(body.replace(/\r?\n/g, "\r\n"))}`;
  return { to, subject, body, url: `mailto:${encodeURIComponent(to).replace("%40", "@")}?${query}` };
}
