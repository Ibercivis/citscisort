import * as oauth from 'oauth4webapi';
import api from './api';

/**
 * Signing in with an Ibercivis account.
 *
 * An offer to link stays in memory until the person accepts or leaves.
 *
 * 1. `startSignIn()` sends the person to the Ibercivis sign-in service with a
 *    PKCE challenge, a `state` and a `nonce`. The verifier, the state and the
 *    nonce stay in `localStorage` for the length of the round trip.
 * 2. The service sends the browser back to `/auth/ibercivis/callback` with an
 *    authorization code. `completeSignIn()` checks the answer, posts the code
 *    with the verifier and the nonce to this project's API, and the API — not
 *    this app — redeems the code with the client secret.
 *
 * So the client id here is public on purpose: on its own it buys nothing. A
 * code obtained with it cannot be exchanged for anything without the secret,
 * which lives in the API's environment.
 *
 * **The protocol work is `oauth4webapi`'s**, as it is in the other Ibercivis
 * web apps: the random values, the S256 challenge, the discovery document, and
 * the check on what comes back — which also refuses an answer carrying a token
 * instead of a code, and reads the `iss` the service identifies itself with
 * (RFC 9207). What is left here is which values go where.
 */

const ISSUER = (import.meta.env.VITE_IBERCIVIS_ACCOUNT_ISSUER || '').replace(/\/$/, '');
const CLIENT_ID = import.meta.env.VITE_IBERCIVIS_ACCOUNT_CLIENT_ID || '';

/** Only what is needed to know who signed in; `config/settings.py` in the API
 *  says what that leaves out and why. */
const SCOPE = 'openid email';

/** Where the verifier, state and nonce wait for the browser to come back: one
 *  entry for each sign-in, named by its `state`. The link in the confirmation
 *  email opens a new tab, and `sessionStorage` would be empty there. */
const STORAGE_PREFIX = 'ibercivis-account-sign-in.';

/** The service sets no total limit: a person can leave its password page open
 *  for hours, and still come back with a valid code. After a day, a sign-in
 *  counts as abandoned. */
const MAX_AGE_MS = 24 * 60 * 60 * 1000;

/** Thrown when another tab finished the sign-in, and when this browser has no
 *  record of it. The two are one thing to whoever reads it. */
export class CannotFinish extends Error {
  constructor() {
    super(
      'This page can no longer finish the sign-in. '
        + 'If you finished it in another tab, you can close this page. If not, please sign in again. '
        + 'If you already confirmed your email address, you do not need to confirm it again.',
    );
  }
}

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

/**
 * The service's own description of itself, read rather than assembled. The
 * issuer is the one configured string; every endpoint comes out of the
 * document it publishes, so this app holds no knowledge of the service's URL
 * shape.
 */
async function signInService() {
  const issuer = new URL(ISSUER);
  try {
    const response = await oauth.discoveryRequest(issuer, {
      // A local stack reaches the service over plain HTTP, at
      // `broker.localhost`. A production build refuses to, which is why this
      // is the dev flag and not a setting: an issuer served over HTTP in
      // production is a misconfiguration that should fail here, before a code
      // is sent over it.
      [oauth.allowInsecureRequests]: import.meta.env.DEV,
    });
    return await oauth.processDiscoveryResponse(issuer, response);
  } catch (error) {
    throw new Error('The Ibercivis sign-in service could not be reached', { cause: error });
  }
}

/** False too for an entry that cannot be read, which would otherwise stop every
 *  later sign-in. */
function canStillFinish(entry) {
  try {
    return Date.now() - JSON.parse(entry).startedAt <= MAX_AGE_MS;
  } catch {
    return false;
  }
}

function deleteExpiredSignIns() {
  for (const key of Object.keys(localStorage)) {
    if (!key.startsWith(STORAGE_PREFIX)) continue;
    if (!canStillFinish(localStorage.getItem(key))) localStorage.removeItem(key);
  }
}

/** Step one: leave for the service. Returns nothing — the page navigates. */
export async function startSignIn() {
  if (!isConfigured()) {
    throw new Error('Signing in with an Ibercivis account is not configured');
  }
  const service = await signInService();
  if (!service.authorization_endpoint) {
    throw new Error('The Ibercivis sign-in service names no authorization endpoint');
  }

  const verifier = oauth.generateRandomCodeVerifier();
  const state = oauth.generateRandomState();
  const nonce = oauth.generateRandomNonce();

  deleteExpiredSignIns();
  localStorage.setItem(
    STORAGE_PREFIX + state,
    JSON.stringify({ verifier, state, nonce, startedAt: Date.now() }),
  );

  const authorize = new URL(service.authorization_endpoint);
  authorize.search = new URLSearchParams({
    client_id: CLIENT_ID,
    response_type: 'code',
    redirect_uri: redirectUri(),
    scope: SCOPE,
    state,
    nonce,
    code_challenge: await oauth.calculatePKCECodeChallenge(verifier),
    code_challenge_method: 'S256',
  }).toString();

  window.location.assign(authorize.href);
}

/**
 * Step two: hand the code to this project's API and keep the token it answers
 * with. `search` is the callback page's query string.
 */
export async function completeSignIn(search) {
  deleteExpiredSignIns();
  const params = new URLSearchParams(search);
  // When another tab finishes the sign-in, the service sends this answer to the
  // tab that waited. The entry stays: the other tab may not have read it yet.
  if (params.get('error_description') === 'authentication_expired') {
    throw new CannotFinish();
  }
  const key = STORAGE_PREFIX + params.get('state');
  const kept = JSON.parse(localStorage.getItem(key) || 'null');
  // Read once, whatever happens next: a verifier left behind is a verifier
  // that can be replayed.
  localStorage.removeItem(key);

  if (!kept) {
    throw new CannotFinish();
  }

  const service = await signInService();
  let answer;
  try {
    answer = oauth.validateAuthResponse(
      service,
      { client_id: CLIENT_ID },
      params,
      kept.state,
    );
  } catch (error) {
    // The one refusal worth repeating to the person: they declined, or the
    // service turned the request down and said why.
    if (error instanceof oauth.AuthorizationResponseError) {
      throw new Error(error.error_description || 'The sign-in was not completed');
    }
    // Only the message: the error itself holds the authorization code.
    console.error('The answer of the Ibercivis sign-in service is not valid:', error.message);
    throw new Error(
      'Signing in with your Ibercivis account did not work. Please try again.',
      { cause: error },
    );
  }

  const code = answer.get('code');
  // `validateAuthResponse` checks the answer is the one this browser asked
  // for; it does not promise a code is in it. Without one there is nothing to
  // redeem, and failing here beats posting `undefined` to the API.
  if (!code) {
    throw new Error('The Ibercivis sign-in service sent no authorization code');
  }

  const { data } = await api.post('/api/auth/ibercivis/', {
    code,
    code_verifier: kept.verifier,
    nonce: kept.nonce,
  });
  if (data.link_ticket) return data;
  return finishSignIn(data);
}

export async function acceptLink(ticket) {
  const { data } = await api.post('/api/auth/ibercivis/link/', {
    link_ticket: ticket, accept: true,
  });
  return finishSignIn(data);
}

async function finishSignIn(data) {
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
