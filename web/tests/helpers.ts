import { Appointment, Client, VaultData } from "../src/lib/core/models";

export const client = (values: object) => Client.parse(values);

export const appointment = (nickname: string, values: object = {}) =>
  Appointment.parse({
    event_id: `evt-${nickname}`,
    nickname,
    raw_title: nickname,
    start: "2026-09-01T09:00:00Z",
    ...values,
  });

export const vault = (values: object = {}) => VaultData.parse(values);

export const count = <T>(items: T[], test: (item: T) => boolean) => items.filter(test).length;
