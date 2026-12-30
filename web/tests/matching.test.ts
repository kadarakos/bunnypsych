import { expect, test } from "vitest";
import {
  ignoreAppointment,
  linkAppointment,
  matchingClients,
  nameCollisions,
  rematch,
  resolveAppointment,
} from "../src/lib/core/matching";
import { appointment, client } from "./helpers";

const kovacs = client({ display_name: "Kovács Anna", invoice_name: "Kovács Anna M.", aliases: ["Anna"] });
const nagy = client({ display_name: "Nagy Anna", aliases: ["Anna"] });

test("matches display names, invoice names and aliases", () => {
  for (const name of [" Anna ", "KOVÁCS ANNA", "Kovács Anna M."]) {
    expect(matchingClients(name, [kovacs])).toEqual([kovacs]);
  }
  expect(matchingClients("Someone else", [kovacs])).toEqual([]);
});

test("archived clients never match", () => {
  expect(matchingClients("Anna", [{ ...kovacs, archived: true }])).toEqual([]);
});

test("a single match links automatically", () => {
  const item = appointment("Anna");
  expect(resolveAppointment(item, [kovacs])).toBe(true);
  expect(item).toMatchObject({ status: "matched", client_id: kovacs.id, link_source: "auto" });
  expect(resolveAppointment(item, [kovacs])).toBe(false);
});

test("a shared name is ambiguous, never guessed", () => {
  const item = appointment("Anna");
  resolveAppointment(item, [kovacs, nagy]);
  expect(item).toMatchObject({ status: "ambiguous", client_id: null });
  expect(nameCollisions([kovacs, nagy])).toEqual([["anna", ["Kovács Anna", "Nagy Anna"]]]);
});

test("ignored sessions stay ignored", () => {
  const item = appointment("Anna");
  ignoreAppointment(item);
  expect(resolveAppointment(item, [kovacs])).toBe(false);
  expect(item).toMatchObject({ status: "ignored", client_id: null, link_source: "ignored" });
});

test("rematching finds new collisions but keeps manual links", () => {
  const auto = appointment("Anna");
  const manual = appointment("Anna");
  resolveAppointment(auto, [kovacs]);
  linkAppointment(manual, kovacs);
  expect(rematch([auto, manual], [kovacs, nagy])).toBe(1);
  expect(auto.status).toBe("ambiguous");
  expect(manual).toMatchObject({ status: "matched", client_id: kovacs.id, link_source: "manual" });
});
