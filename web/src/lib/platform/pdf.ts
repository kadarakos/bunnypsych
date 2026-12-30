/** Invoice PDFs, made in the browser by Typst. The compiler is large, so it loads on first use. */

import regularFont from "@expo-google-fonts/inter/400Regular/Inter_400Regular.ttf?url";
import boldFont from "@expo-google-fonts/inter/700Bold/Inter_700Bold.ttf?url";
import compilerModule from "@myriaddreamin/typst-ts-web-compiler/pkg/typst_ts_web_compiler_bg.wasm?url";
import type { TypstCompiler } from "@myriaddreamin/typst-ts-web-compiler";
import { compact } from "../core/decimal";
import type { Invoice, PracticeSettings } from "../core/models";
import template from "./invoice.typ?raw";

const MAIN = "/invoice.typ";
const DIAGNOSTICS_AS_TEXT = 2;
let compiler: Promise<TypstCompiler> | undefined;

async function fetchBytes(url: string): Promise<Uint8Array> {
  const response = await fetch(url);
  if (!response.ok) throw new Error("Could not load the PDF fonts. Check your connection.");
  return new Uint8Array(await response.arrayBuffer());
}

async function loadCompiler(): Promise<TypstCompiler> {
  const { default: load, TypstCompilerBuilder } = await import("@myriaddreamin/typst-ts-web-compiler");
  const [fonts] = await Promise.all([
    Promise.all([regularFont, boldFont].map(fetchBytes)),
    load({ module_or_path: compilerModule }),
  ]);
  const builder = new TypstCompilerBuilder();
  for (const font of fonts) await builder.add_raw_font(font);
  const instance = await builder.build();
  instance.add_source(MAIN, template);
  return instance;
}

/** Contact and bank details come from the settings because invoices do not store them. */
function templateData(invoice: Invoice, practice: PracticeSettings) {
  const { phone, iban, bic, invoice_footer: footer } = practice;
  return {
    ...invoice,
    number: invoice.number ?? "DRAFT",
    vat_rate: compact(invoice.vat_rate),
    items: invoice.items.map((item) => ({ ...item, quantity: compact(item.quantity) })),
    phone,
    iban,
    bic,
    footer,
  };
}

export async function invoicePdf(invoice: Invoice, practice: PracticeSettings): Promise<Blob> {
  compiler ??= loadCompiler().catch((error) => {
    compiler = undefined;
    throw error;
  });
  const inputs = [["invoice", JSON.stringify(templateData(invoice, practice))]];
  const { result, diagnostics } = (await compiler).compile(MAIN, inputs, "pdf", DIAGNOSTICS_AS_TEXT);
  if (!result) throw new Error(`Could not create the PDF: ${diagnostics?.join("; ") ?? "unknown error"}`);
  return new Blob([result], { type: "application/pdf" });
}

export function invoiceFileName(invoice: Invoice): string {
  return `invoice_${(invoice.number ?? invoice.id).replace(/[^\w.-]+/g, "_")}.pdf`;
}
