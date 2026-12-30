import { expect, test } from "@playwright/test";
import { createVault, open, press, watchErrors } from "./helpers";

const SCOPE = "https://www.googleapis.com/auth/calendar.readonly";
const FAKE_SIGN_IN = `window.google = { accounts: { oauth2: {
  initTokenClient: (config) => ({ requestAccessToken: () => {
    window.signIns = (window.signIns ?? 0) + 1;
    config.callback({ access_token: "secret-token", expires_in: 3600, scope: "${SCOPE}" });
  } }),
  revoke: (token, done) => done(),
} } };`;

test("connects Google, imports sessions and never stores the token", async ({ page }) => {
  const errors = watchErrors(page);
  await page.route("https://accounts.google.com/gsi/client", (route) =>
    route.fulfill({ contentType: "text/javascript", body: FAKE_SIGN_IN }),
  );
  const authorizations: (string | undefined)[] = [];
  await page.route("https://www.googleapis.com/calendar/v3/**", (route) => {
    const request = route.request();
    const headers = { "access-control-allow-origin": "*", "access-control-allow-headers": "authorization" };
    if (request.method() === "OPTIONS") return route.fulfill({ headers });
    authorizations.push(request.headers().authorization);
    const items = request.url().includes("calendarList")
      ? [{ id: "practice", summary: "Practice", timeZone: "Europe/Berlin" }]
      : [
          { id: "1", summary: "Session with Anna.", start: { dateTime: "2026-09-02T09:00:00+02:00" } },
          { id: "2", summary: "Dentist", start: { dateTime: "2026-09-02T12:00:00+02:00" } },
        ];
    return route.fulfill({ headers, json: { items } });
  });

  await createVault(page);
  await open(page, "Settings");
  await press(page, "Calendar");
  await press(page, "Connect Google Calendar");
  await page.getByLabel("Title patterns").fill("Session with (client) and (nickname)");
  await expect(page.getByText("only one placeholder")).toBeVisible();
  await page.getByLabel("Title patterns").fill("Session with (nickname).");
  await expect(page.getByText("Client nickname: Anna")).toBeVisible();
  await press(page, "Add calendar");
  await expect(page.getByRole("status")).toContainText("Practice saved");

  await open(page, "Sync");
  await press(page, "Fetch sessions");
  await expect(page.getByRole("cell", { name: /^Wed 2 Sept? 2026, 09:00$/ })).toBeVisible();
  await expect(page.getByText("Dentist")).toHaveCount(0);
  await press(page, "Import 1 session");
  await expect(page.getByRole("status")).toContainText("1 session added");

  expect(await page.evaluate(() => (window as unknown as { signIns: number }).signIns)).toBe(1);
  expect(new Set(authorizations)).toEqual(new Set(["Bearer secret-token"]));
  expect(await page.evaluate(() => JSON.stringify([{ ...localStorage }, { ...sessionStorage }]))).not.toContain("secret");
  expect(errors).toEqual([]);
});

test("a second tab cannot overwrite newer changes", async ({ page, context }) => {
  await createVault(page);
  const second = await context.newPage();
  await second.goto("/");
  await second.getByLabel("Passphrase", { exact: true }).fill("correct horse battery staple");
  await press(second, "Unlock");
  for (const [tab, name] of [[page, "First"], [second, "Second"]] as const) {
    await open(tab, "Clients");
    await tab.getByLabel("Name", { exact: true }).fill(name);
    await press(tab, "Add client");
  }
  await expect(page.getByRole("status")).toContainText("First saved");
  await expect(second.getByRole("alert")).toContainText("changed in another tab");
});
