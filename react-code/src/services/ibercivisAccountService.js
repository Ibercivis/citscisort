import api from './api';

/**
 * Signing in with an Ibercivis account.
 *
 * Two steps, and the browser never holds anything worth stealing in either.
 *
 * 1. `startSignIn()` sends the person to the Ibercivis sign-in service with a
 *    PKCE challenge, a `state` and a `nonce`. The verifier, the state and the
 *    nonce stay in `sessionStorage` for the length of the round trip.
 * 2. The service sends the browser back to `/auth/ibercivis/callback` with an
 *    authorization code. `completeSignIn()` checks the `state`, posts the code
 *    with the verifier and the nonce to this project's API, and the API — not
 *    this app — redeems the code with the client secret.
 *
 * So the client id here is public on purpose: on its own it buys nothing. A
 * code obtained with it cannot be exchanged for anything without the secret,
 * which lives in the API's environment.
 */

const ISSUER = (import.meta.env.VITE_IBERCIVIS_ACCOUNT_ISSUER || '').replace(/\/$/, '');
const CLIENT_ID = import.meta.env.VITE_IBERCIVIS_ACCOUNT_CLIENT_ID || '';

/** Where the verifier, state and nonce wait for the browser to come back. */
const STORAGE_KEY = 'ibercivis-account-sign-in';

/** The page the service sends the code back to. */
export const callbackPath = '/auth/ibercivis/callback';

/**
 * The exact address this app asks the service to send the code to.
 *
 * Three places name it — here, the API's `IBERCIVIS_ACCOUNT_REDIRECT_URI`, and
 * the registration the service holds — and all three have to be the same
 * string. The API redeems the code with its own copy, so a disagreement is an
 * `invalid_grant` after a sign-in that looked fine.
 *
 * It defaults to this app's own origin, which is right whenever the API's
 * `FRONTEND_URL` is where the app is really served. `VITE_IBERCIVIS_ACCOUNT_REDIRECT_URI`
 * is the way to make them agree when it is not, rather than a code change.
 */
export const redirectUri = () =>
  import.meta.env.VITE_IBERCIVIS_ACCOUNT_REDIRECT_URI
  || `${window.location.origin}${callbackPath}`;

/** Whether to offer this way in at all. Unconfigured, the button is not shown
 *  rather than shown and broken. */
export const isConfigured = () => Boolean(ISSUER && CLIENT_ID);

const randomValue = (bytes = 32) =>
  base64url(window.crypto.getRandomValues(new Uint8Array(bytes)));

function base64url(bytes) {
  let binary = '';
  for (const byte of new Uint8Array(bytes)) binary += String.fromCharCode(byte);
  return window.btoa(binary).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
}

async function challengeFor(verifier) {
  const digest = await window.crypto.subtle.digest(
    'SHA-256',
    new TextEncoder().encode(verifier),
  );
  return base64url(digest);
}

/**
 * The service's own description of itself, read rather than assembled. The
 * issuer is the one configured string; every endpoint comes out of the
 * document it publishes, so this app holds no knowledge of the service's URL
 * shape.
 */
async function serviceEndpoints() {
  const response = await fetch(`${ISSUER}/.well-known/openid-configuration`);
  if (!response.ok) {
    throw new Error('The Ibercivis sign-in service could not be reached');
  }
  return response.json();
}

/** Step one: leave for the service. Returns nothing — the page navigates. */
export async function startSignIn() {
  if (!isConfigured()) {
    throw new Error('Signing in with an Ibercivis account is not configured');
  }
  const endpoints = await serviceEndpoints();
  const verifier = randomValue(64);
  const state = randomValue();
  const nonce = randomValue();

  sessionStorage.setItem(STORAGE_KEY, JSON.stringify({ verifier, state, nonce }));

  const query = new URLSearchParams({
    client_id: CLIENT_ID,
    response_type: 'code',
    redirect_uri: redirectUri(),
    // Only what is needed to know who signed in; `config/settings.py` in the
    // API says what that leaves out and why.
    scope: 'openid email',
    state,
    nonce,
    code_challenge: await challengeFor(verifier),
    code_challenge_method: 'S256',
  });

  window.location.assign(`${endpoints.authorization_endpoint}?${query}`);
}

/**
 * Step two: hand the code to this project's API and keep the token it answers
 * with. `search` is the callback page's query string.
 */
export async function completeSignIn(search) {
  const returned = new URLSearchParams(search);
  const kept = JSON.parse(sessionStorage.getItem(STORAGE_KEY) || 'null');
  // Read once, whatever happens next: a verifier left behind is a verifier
  // that can be replayed.
  sessionStorage.removeItem(STORAGE_KEY);

  if (returned.get('error')) {
    throw new Error(returned.get('error_description') || 'The sign-in was not completed');
  }
  const code = returned.get('code');
  if (!code || !kept) {
    throw new Error('This sign-in did not start in this browser');
  }
  if (returned.get('state') !== kept.state) {
    throw new Error('This sign-in did not start in this browser');
  }

  const { data } = await api.post('/api/auth/ibercivis/', {
    code,
    code_verifier: kept.verifier,
    nonce: kept.nonce,
  });
  localStorage.setItem('token', data.key);

  const { data: account } = await api.get('/api/auth/user/');
  let person = account;
  try {
    const { data: profile } = await api.get('/api/profiles/me/');
    person = {
      ...account,
      display_name: profile.display_name,
      first_name: profile.first_name,
      last_name: profile.last_name,
    };
  } catch {
    // The profile is gated on accepting the current Terms and Privacy
    // versions, which a first arrival has not done yet. The modal that asks
    // comes next either way.
  }

  localStorage.setItem('user', JSON.stringify(person));
  return { key: data.key, user: person };
}

export default { isConfigured, startSignIn, completeSignIn, callbackPath, redirectUri };
