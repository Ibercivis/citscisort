/**
 * How the Ibercivis sign-in checks find their way around CitSciSort: which
 * page to sign in on, what to press, where a person sees their own account.
 * Every label below is one a person reads on the page.
 *
 * The checks run twice: with IBERCIVIS_ACCOUNT_ONLY off (`existingAccounts`)
 * and with it on (`closedState`).
 */

import { type Trying, type WayIn, absent, setting } from "#conformance-suite";

const base = setting("CITSCISORT_WEB_BASE_URL", "http://localhost:3020");

// An account `seed_local` makes, with a password and a confirmed address.
const ada = {
  email: setting("CITSCISORT_EXISTING_EMAIL", "ada@example.invalid"),
  password: setting(
    "CITSCISORT_EXISTING_PASSWORD",
    "local-development-password",
  ),
  shownAs: setting("CITSCISORT_EXISTING_SHOWN_AS", "ada@example.invalid"),
};

/** A request the web app sends to the API, and the code the API refuses it
 *  with while IBERCIVIS_ACCOUNT_ONLY is on. */
function closedRoute(
  path: string,
  body: (trying: Trying) => Record<string, string>,
): WayIn {
  return {
    refusal: /"code":\s*"ibercivis_account_only"/,
    attempt: (trying) =>
      fetch(`${base}${path}`, {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify(body(trying)),
        signal: AbortSignal.timeout(5_000),
      }),
  };
}

export default {
  name: "CitSciSort",
  base,

  signInPath: "/login",
  ibercivisOffer: (page) =>
    page.getByRole("button", { name: "Sign in with Ibercivis" }),
  profilePath: "/account",

  existingAccounts: { ...ada, registration: { signUpPath: "/register" } },

  closedState: {
    account: ada,
    registration: {
      signUpPath: "/register",
      ...closedRoute("/api/auth/registration/", ({ newAddress }) => ({
        email: newAddress,
        password1: "a-new-and-long-enough-password",
        password2: "a-new-and-long-enough-password",
      })),
    },
    passwordSignIn: closedRoute("/api/auth/login/", ({ account }) => ({
      email: account.email,
      password: account.password,
    })),
    passwordReset: closedRoute("/api/auth/password/reset/", ({ account }) => ({
      email: account.email,
    })),
    // No real Google token can be made here, so the API refuses this one with
    // the setting off too, but without the code.
    ownProviders: {
      Google: closedRoute("/api/auth/google/", () => ({
        access_token: "not-a-google-token",
        id_token: "not-a-google-token",
      })),
    },
  },

  anonymousUse: absent(
    "CitSciSort is used with an account: classifying, the statistics and " +
      "the debates all ask for one",
  ),
  mobile: absent("CitSciSort has no mobile app"),

  async arrive(page) {
    // The callback page signs the person in and goes to the dashboard. With
    // IBERCIVIS_ACCOUNT_ONLY on, it first offers to link an account that
    // already has the person's address.
    const atDashboard = (url: URL) => url.pathname === "/dashboard";
    const link = page.getByRole("button", { name: "Accept and link account" });
    await Promise.race([link.waitFor(), page.waitForURL(atDashboard)]);
    if (await link.isVisible()) {
      await link.click();
      await page.waitForURL(atDashboard);
    }
    // An account that has not accepted the current Terms and Privacy Policy
    // is asked to on the dashboard, before anything else.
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
