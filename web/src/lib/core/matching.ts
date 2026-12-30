/** Rules for linking calendar nicknames to clients. Ambiguous names are never guessed. */

import { utcNow } from "./dates";
import type { Appointment, Client } from "./models";
import { normalizeName } from "./patterns";

export function matchKeys(client: Client): Set<string> {
  const names = [client.display_name, client.invoice_name, ...client.aliases];
  return new Set(names.map(normalizeName).filter(Boolean));
}

export function matchingClients(nickname: string, clients: Client[]): Client[] {
  const key = normalizeName(nickname);
  return key ? clients.filter((client) => !client.archived && matchKeys(client).has(key)) : [];
}

/** Apply automatic matching to one session. Returns whether its link changed. */
export function resolveAppointment(appointment: Appointment, clients: Client[]): boolean {
  const locked = appointment.removed || appointment.invoice_id !== null;
  if (locked || appointment.link_source !== "auto" || appointment.status === "ignored") return false;

  const matches = matchingClients(appointment.nickname, clients);
  const status = matches.length === 1 ? "matched" : matches.length > 1 ? "ambiguous" : "unmatched";
  const client_id = matches.length === 1 ? matches[0]!.id : null;
  if (appointment.status === status && appointment.client_id === client_id) return false;

  Object.assign(appointment, { status, client_id, updated_at: utcNow() });
  return true;
}

export function rematch(appointments: Appointment[], clients: Client[]): number {
  return appointments.filter((appointment) => resolveAppointment(appointment, clients)).length;
}

/** Link by hand. Later automatic matching leaves the link alone. */
export function linkAppointment(appointment: Appointment, client: Client): void {
  Object.assign(appointment, {
    client_id: client.id,
    status: "matched",
    link_source: "manual",
    updated_at: utcNow(),
  });
}

export function ignoreAppointment(appointment: Appointment): void {
  Object.assign(appointment, {
    client_id: null,
    status: "ignored",
    link_source: "ignored",
    updated_at: utcNow(),
  });
}

export function unresolvedAppointments(appointments: Appointment[]): Appointment[] {
  return appointments
    .filter((item) => !item.removed && (item.status === "unmatched" || item.status === "ambiguous"))
    .sort((a, b) => Date.parse(a.start) - Date.parse(b.start));
}

/** Names shared by more than one active client. */
export function nameCollisions(clients: Client[]): [name: string, clients: string[]][] {
  const groups = new Map<string, string[]>();
  for (const client of clients.filter((item) => !item.archived)) {
    for (const key of matchKeys(client)) groups.set(key, [...(groups.get(key) ?? []), client.display_name]);
  }
  return [...groups].filter(([, names]) => names.length > 1).sort(([a], [b]) => a.localeCompare(b));
}
