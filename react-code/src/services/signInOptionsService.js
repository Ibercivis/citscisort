import { useEffect, useState } from 'react';
import axios from 'axios';

/**
 * Whether the API takes only an Ibercivis account (`IBERCIVIS_ACCOUNT_ONLY` in
 * `api/config/settings.py`). With it on, the API refuses signing in with a
 * password, the password reset and Google, so the pages that offer them ask
 * here first and show none of it. With it on, the email address also changes
 * only in the Ibercivis account, and the API names the page where it does.
 *
 * Asked once per page load. Plain `axios`, not `api`, so a failure is not
 * shown to the person as an error: it counts as "no", and the API still
 * refuses whatever it has closed. A sign-in page with nothing on it is worse
 * than one form too many.
 */

let request = null;

function fetchSignInOptions() {
  request ??= axios
    .get(`${import.meta.env.VITE_API_URL}/api/auth/sign-in-options/`)
    .then((response) => response.data ?? {})
    .catch(() => {
      request = null;
      return {};
    });
  return request;
}

export function fetchIbercivisAccountOnly() {
  return fetchSignInOptions().then((options) => options.ibercivis_account_only === true);
}

/** The page of the Ibercivis account where a person changes their address, or `null`. */
export function fetchAccountConsoleUrl() {
  return fetchSignInOptions().then((options) => (
    options.ibercivis_account_only === true && typeof options.account_console_url === 'string'
      ? options.account_console_url
      : null
  ));
}

function useAnswer(fetchAnswer) {
  const [answer, setAnswer] = useState(null);

  useEffect(() => {
    let current = true;
    fetchAnswer().then((value) => {
      if (current) setAnswer(value);
    });
    return () => {
      current = false;
    };
  }, [fetchAnswer]);

  return answer;
}

/** `null` until the API has answered, then `true` or `false`. */
export function useIbercivisAccountOnly() {
  return useAnswer(fetchIbercivisAccountOnly);
}

/** `null` until the API has answered, and `null` too when there is no such page. */
export function useAccountConsoleUrl() {
  return useAnswer(fetchAccountConsoleUrl);
}
