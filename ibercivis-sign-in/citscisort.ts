/**
 * How the Ibercivis sign-in checks find their way around CitSciSort: which
 * page to sign in on, what to press, where a person sees their own account.
 * Every label below is one a person reads on the page.
 */

import { absent, setting } from "#conformance-suite";

const base = setting("CITSCISORT_WEB_BASE_URL", "http://localhost:3020");

export default {
  name: "CitSciSort",
  base,

  signInPath: "/login",
  ibercivisOffer: (page) =>
    page.getByRole("button", { name: "Sign in with Ibercivis" }),
  profilePath: "/account",
  registration: absent(
    "CitSciSort keeps its own registration until IBERCIVIS_ACCOUNT_ONLY " +
      "closes it, and these checks run with that setting off",
  ),

  // An account `seed_local` makes, signing in with its password as before.
  existingAccounts: {
    email: setting("CITSCISORT_EXISTING_EMAIL", "ada@example.invalid"),
    password: setting(
      "CITSCISORT_EXISTING_PASSWORD",
      "local-development-password",
    ),
    shownAs: setting("CITSCISORT_EXISTING_SHOWN_AS", "ada@example.invalid"),
  },

  anonymousUse: absent(
    "CitSciSort is used with an account: classifying, the statistics and " +
      "the debates all ask for one",
  ),
  mobile: absent("CitSciSort has no mobile app"),

  async arrive(page) {
    // The callback page signs the person in and goes to the dashboard. An
    // account that has not accepted the current Terms and Privacy Policy is
    // asked to there, before anything else.
    await page.waitForURL((url) => url.pathname === "/dashboard");
    // Whether it has to, asked of the API as the web app asks it. The dialog
    // is no answer: it opens only once the app has heard back, which can be
    // after the dashboard is already showing.
    const needsAcceptance = await page.evaluate(async () => {
      const response = await fetch("/api/auth/legal-status/", {
        headers: { Authorization: `Token ${localStorage.getItem("token")}` },
      });
      if (!response.ok) {
        throw new Error(`/api/auth/legal-status/ answered ${response.status}.`);
      }
      return (await response.json()).needs_acceptance === true;
    });
    if (!needsAcceptance) return;
    const dialog = page.getByRole("dialog");
    const accept = dialog.getByRole("button", { name: "Accept & continue" });
    await accept.waitFor();
    for (const box of await dialog.getByRole("checkbox").all()) {
      await box.check();
    }
    await accept.click();
    await dialog.waitFor({ state: "hidden" });
  },

  async personIdentifier(page) {
    await page.goto(`${base}/account`);
    return (await page.getByLabel("Ibercivis account").innerText()).trim();
  },

  async pressSignOut(page) {
    // "Logout" is in the menu behind the person's avatar, at the foot of the
    // side menu. The avatar shows initials, so it is found by being one.
    await page.goto(`${base}/dashboard`);
    await page.locator("button:has(.MuiAvatar-root)").first().click();
    await page.getByRole("menuitem", { name: "Logout" }).click();
  },
};
