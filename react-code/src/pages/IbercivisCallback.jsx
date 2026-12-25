import { useEffect, useRef, useState } from 'react';
import { useNavigate, Link as RouterLink, useLocation } from 'react-router-dom';
import { Alert, Box, Button, CircularProgress, Link, Paper, Stack, Typography } from '@mui/material';
import { CURRENT_TERMS_VERSION, CURRENT_PRIVACY_VERSION } from '../config/legal';
import { useAuth } from '../context/AuthContext';
import { CannotFinish } from '../services/ibercivisAccountService';

function signInError(error) {
  return error.response?.data?.non_field_errors?.[0]
    || error.response?.data?.detail
    || error.message
    || 'The sign-in was not completed';
}

function LinkOffer({ offer, onAccept, onDecline }) {
  return (
    <Stack spacing={2} sx={{ overflowWrap: 'anywhere' }}>
      <Typography component="h1" variant="h5">Link your CitSciSort account?</Typography>
      <Typography>
        We found your account for <strong>{offer.email}</strong>. Linking lets you use
        Ibercivis to sign in to that account and keep your profile and classifications.
      </Typography>
      <Typography>
        By linking, you accept the CitSciSort{' '}
        <Link href="/about?tab=terms" target="_blank" rel="noopener noreferrer">
          Terms of Use ({offer.terms_version})
        </Link>{' '}and{' '}
        <Link href="/about?tab=privacy" target="_blank" rel="noopener noreferrer">
          Privacy Policy ({offer.privacy_version})
        </Link>.
      </Typography>
      <Typography variant="body2">
        If you decline, you stay signed out of CitSciSort. Your account stays unchanged
        and no second account is created. For access, export or deletion without signing
        in, email <Link href="mailto:ethics@ibercivis.es">ethics@ibercivis.es</Link>.
      </Typography>
      <Button variant="contained" onClick={onAccept}>Accept and link account</Button>
      <Button onClick={onDecline}>Decline</Button>
    </Stack>
  );
}

const IbercivisCallback = () => {
  const navigate = useNavigate();
  const location = useLocation();
  const { completeIbercivisSignIn, acceptIbercivisLink } = useAuth();
  const [offer, setOffer] = useState(null);
  const [problem, setProblem] = useState('');
  // Not an error: the person usually finished in another tab.
  const [expired, setExpired] = useState(false);
  // The code may be redeemed once. A second run — React's development double
  // render, or a refresh — would post a code the service has already spent.
  const started = useRef(false);

  useEffect(() => {
    if (started.current) return;
    started.current = true;

    completeIbercivisSignIn(location.search)
      .then((result) => {
        if (!result.link_ticket) {
          navigate('/dashboard', { replace: true });
        } else if (result.terms_version !== CURRENT_TERMS_VERSION
          || result.privacy_version !== CURRENT_PRIVACY_VERSION) {
          setProblem('The legal documents have changed. Reload CitSciSort and sign in again.');
        } else {
          setOffer(result);
        }
      })
      .catch((error) => {
        setExpired(error instanceof CannotFinish);
        setProblem(signInError(error));
      });
  }, [completeIbercivisSignIn, location.search, navigate]);

  const accept = async () => {
    setOffer(null);
    try {
      await acceptIbercivisLink(offer.link_ticket);
      navigate('/dashboard', { replace: true });
    } catch (error) {
      setProblem(signInError(error));
    }
  };

  return (
    <Stack sx={{ minHeight: '60vh', justifyContent: 'center', alignItems: 'center', p: 3 }}>
      <Paper elevation={3} sx={{ p: 4, maxWidth: 480, width: '100%' }}>
        {offer ? (
          <LinkOffer
            offer={offer}
            onAccept={accept}
            onDecline={() => navigate('/login', { replace: true })}
          />
        ) : problem ? (
          <Box sx={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
            <Typography component="h1" variant="h6">
              {expired ? 'This page has expired' : 'Not signed in'}
            </Typography>
            <Alert severity={expired ? 'info' : 'error'}>{problem}</Alert>
            <Button component={RouterLink} to="/login" variant="contained">
              Back to sign in
            </Button>
          </Box>
        ) : (
          <Box sx={{ display: 'flex', alignItems: 'center', gap: 2 }}>
            <CircularProgress size={24} />
            <Typography>Signing you in...</Typography>
          </Box>
        )}
      </Paper>
    </Stack>
  );
};

export default IbercivisCallback;
