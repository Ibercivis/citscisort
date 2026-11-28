import { useState } from 'react';
import { Alert, Box, Button, Divider, Typography } from '@mui/material';
import { isConfigured, startSignIn } from '../services/ibercivisAccountService';

/**
 * The button that sends somebody to the Ibercivis sign-in service, and the
 * sentence that has to be read before they press it.
 *
 * The sentence is the point. An Ibercivis account that arrives at an address
 * this project already has an account for is refused, and one that arrives at a
 * new address gets a **separate** account with none of the classifications the
 * person may already have made here. Saying so afterwards is no use, so it is
 * said here, in the order it happens.
 */
const IbercivisSignInButton = ({ label = 'Sign in with an Ibercivis account' }) => {
  const [leaving, setLeaving] = useState(false);
  const [problem, setProblem] = useState('');

  if (!isConfigured()) return null;

  const go = async () => {
    setLeaving(true);
    setProblem('');
    try {
      await startSignIn();
    } catch (error) {
      setProblem(error.message);
      setLeaving(false);
    }
  };

  return (
    <>
      <Divider sx={{ my: 1 }}>
        <Typography variant="caption" color="text.secondary">or</Typography>
      </Divider>
      <Box sx={{ display: 'flex', flexDirection: 'column', gap: 1 }}>
        <Button fullWidth variant="outlined" onClick={go} disabled={leaving}>
          {leaving ? 'Taking you to Ibercivis...' : label}
        </Button>
        <Typography variant="caption" color="text.secondary">
          An Ibercivis account is one account across the Ibercivis projects. Here it
          creates a <strong>separate</strong> account: it does not join an account you
          already have on CitSciSort, and it starts with none of your earlier
          classifications. If this email address already has an account here, sign in
          with your email and password instead.
        </Typography>
        {problem && <Alert severity="error">{problem}</Alert>}
      </Box>
    </>
  );
};

export default IbercivisSignInButton;
