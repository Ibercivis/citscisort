import { useState } from 'react';
import { Alert, Box, Button, Divider, Typography } from '@mui/material';
import { isConfigured, startSignIn } from '../services/ibercivisAccountService';
import { useIbercivisAccountOnly } from '../services/signInOptionsService';

const IbercivisSignInButton = ({ label = 'Sign in with Ibercivis' }) => {
  const [leaving, setLeaving] = useState(false);
  const [problem, setProblem] = useState('');
  // Beside a password form and Google only while the API takes them.
  const ownWaysIn = useIbercivisAccountOnly() === false;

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
      {ownWaysIn && (
        <Divider sx={{ my: 1 }}>
          <Typography variant="caption" color="text.secondary">or</Typography>
        </Divider>
      )}
      <Box sx={{ display: 'flex', flexDirection: 'column', gap: 1 }}>
        <Button fullWidth variant="outlined" onClick={go} disabled={leaving}>
          {leaving ? 'Signing in...' : label}
        </Button>
        {ownWaysIn ? (
          <Typography variant="caption" color="text.secondary">
            Already have an account? Use your confirmed address. If linking is available,
            you’ll be asked to link your account and keep your classifications. Otherwise,
            sign in as usual with your password or Google. A new address creates a separate
            account without your earlier classifications.
          </Typography>
        ) : (
          <Typography variant="caption" color="text.secondary">
            Already have an account? Use its confirmed address, and you’ll be asked to link it
            and keep your classifications. A new address creates a separate account without
            your earlier classifications.
          </Typography>
        )}
        {problem && <Alert severity="error">{problem}</Alert>}
      </Box>
    </>
  );
};

export default IbercivisSignInButton;
