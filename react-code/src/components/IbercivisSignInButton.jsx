import { useState } from 'react';
import { Alert, Box, Button, Divider, Typography } from '@mui/material';
import { isConfigured, startSignIn } from '../services/ibercivisAccountService';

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
          Use the email address you confirmed here to keep your classifications.
          If linking is available, you’ll be asked before your accounts are linked.
          A new address creates a separate CitSciSort account.
        </Typography>
        {problem && <Alert severity="error">{problem}</Alert>}
      </Box>
    </>
  );
};

export default IbercivisSignInButton;
