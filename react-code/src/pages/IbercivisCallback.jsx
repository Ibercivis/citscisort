import { useEffect, useRef, useState } from 'react';
import { useNavigate, Link as RouterLink, useLocation } from 'react-router-dom';
import { Alert, Box, Button, CircularProgress, Paper, Stack, Typography } from '@mui/material';
import { useAuth } from '../context/AuthContext';

/**
 * Where the Ibercivis sign-in service sends the browser back to, with an
 * authorization code in the query string. The code goes straight to this
 * project's API, which redeems it; this page only waits and then gets out of
 * the way.
 */
const IbercivisCallback = () => {
  const navigate = useNavigate();
  const location = useLocation();
  const { completeIbercivisSignIn } = useAuth();
  const [problem, setProblem] = useState('');
  // The code may be redeemed once. A second run — React's development double
  // render, or a refresh — would post a code the service has already spent.
  const started = useRef(false);

  useEffect(() => {
    if (started.current) return;
    started.current = true;

    completeIbercivisSignIn(location.search)
      .then(() => navigate('/dashboard', { replace: true }))
      .catch((error) => setProblem(
        error.response?.data?.non_field_errors?.[0]
        || error.response?.data?.detail
        || error.message
        || 'The sign-in was not completed',
      ));
  }, [completeIbercivisSignIn, location.search, navigate]);

  return (
    <Stack sx={{ minHeight: '60vh', justifyContent: 'center', alignItems: 'center', p: 3 }}>
      <Paper elevation={3} sx={{ p: 4, maxWidth: 480, width: '100%' }}>
        {problem ? (
          <Box sx={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
            <Typography component="h1" variant="h6">Not signed in</Typography>
            <Alert severity="error">{problem}</Alert>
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
