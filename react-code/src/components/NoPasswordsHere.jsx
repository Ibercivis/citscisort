import { Link as RouterLink } from 'react-router-dom';
import { Box, Link, Typography } from '@mui/material';

/**
 * What a password reset page shows instead of its form while
 * `IBERCIVIS_ACCOUNT_ONLY` is on. Nothing until the API has answered, so no
 * form appears that the API would refuse.
 */
const NoPasswordsHere = ({ answered }) => {
  if (!answered) return null;

  return (
    <>
      <Typography variant="body2" sx={{ lineHeight: 1.7 }}>
        CitSciSort accounts no longer use a password. Sign in with your Ibercivis
        account, using the email address of your CitSciSort account.
      </Typography>
      <Box sx={{ textAlign: 'center', mt: 2 }}>
        <Link component={RouterLink} to="/login" variant="body2">
          Go to Sign In
        </Link>
      </Box>
    </>
  );
};

export default NoPasswordsHere;
