import { useEffect, useState } from 'react';
import axios from 'axios';

/**
 * Whether the API takes only an Ibercivis account (`IBERCIVIS_ACCOUNT_ONLY` in
 * `api/config/settings.py`). With it on, the API refuses signing in with a
 * password, the password reset and Google, so the pages that offer them ask
 * here first and show none of it.
 *
 * Asked once per page load. Plain `axios`, not `api`, so a failure is not
 * shown to the person as an error: it counts as "no", and the API still
 * refuses whatever it has closed. A sign-in page with nothing on it is worse
 * than one form too many.
 */

let request = null;

export function fetchIbercivisAccountOnly() {
  request ??= axios
    .get(`${import.meta.env.VITE_API_URL}/api/auth/sign-in-options/`)
    .then((response) => response.data?.ibercivis_account_only === true)
    .catch(() => {
      request = null;
      return false;
    });
  return request;
}

/** `null` until the API has answered, then `true` or `false`. */
export function useIbercivisAccountOnly() {
  const [only, setOnly] = useState(null);

  useEffect(() => {
    let current = true;
    fetchIbercivisAccountOnly().then((value) => {
      if (current) setOnly(value);
    });
    return () => {
      current = false;
    };
  }, []);

  return only;
}
