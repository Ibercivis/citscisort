import { useState } from 'react';
import { Alert, Box, Button, Divider, Typography } from '@mui/material';
import { isConfigured, startSignIn } from '../services/ibercivisAccountService';

/**
 * The button that sends somebody to the Ibercivis sign-in service, and the
 * sentence that has to be read before they press it.
 *
 * The sentence is there because the two things it says are consequences: an
 * arrival at an address this project already has an account for is refused,
 * and an arrival at a new address gets a separate account carrying none of the
 * classifications the person may have made here. Saying either afterwards is
 * no use.
 *
 * **The wording is not settled** and no test asserts it. A UX review owns it,
 * and the label follows `Sign in with Google` until then.
 */
const IbercivisSignInButton = ({ label = 'Sign in with Ibercivis' }) => {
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
          {leaving ? 'Signing in...' : label}
        </Button>
        <Typography variant="caption" color="text.secondary">
          This creates a separate CitSciSort account, with none of your earlier
          classifications. If this email address already has an account here, sign in
          with your email and password instead.
        </Typography>
        {problem && <Alert severity="error">{problem}</Alert>}
      </Box>
    </>
  );
};

export default IbercivisSignInButton;
