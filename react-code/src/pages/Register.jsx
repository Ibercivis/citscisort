import logo from '../assets/logo.png';
import { useEffect } from 'react';
import { useNavigate, Link as RouterLink } from 'react-router-dom';
import {
  Box,
  Button,
  Typography,
  Paper,
  Link,
  Stack,
  CssBaseline,
} from '@mui/material';
import { useAuth } from '../context/AuthContext';
import IbercivisSignInButton from '../components/IbercivisSignInButton';
import { isConfigured } from '../services/ibercivisAccountService';

/**
 * New accounts are made with an Ibercivis account, not here.
 *
 * This page used to hold the sign-up form. CitSciSort no longer takes
 * registrations of its own on the web: an Ibercivis account is one account
 * across the Ibercivis projects, and keeping a second password store here
 * beside it is what this change exists to stop.
 *
 * The route stays, rather than going away, because bookmarks and the sign-in
 * page both point at it — and somebody who lands here needs to be told where
 * to go rather than shown a 404.
 *
 * Everybody who already has an account on CitSciSort keeps signing in with
 * their email and password or with Google until the API's
 * `IBERCIVIS_ACCOUNT_ONLY` is turned on; the sign-in page then offers only an
 * Ibercivis account, which links to the account they already have.
 *
 * The page reads `isConfigured()` for the same reason the button does. Where
 * the Ibercivis sign-in is not switched on there is nothing to send anybody
 * to, and copy promising a trip that cannot start is worse than the 404 this
 * route was kept to avoid.
 */
const Register = () => {
  const navigate = useNavigate();
  const { isAuthenticated } = useAuth();
  const ibercivisAvailable = isConfigured();

  useEffect(() => {
    if (isAuthenticated) {
      navigate('/dashboard');
    }
  }, [isAuthenticated, navigate]);

  return (
    <>
      <CssBaseline enableColorScheme />
      <Stack
        direction="column"
        component="main"
        sx={[
          {
            justifyContent: 'center',
            minHeight: '100vh',
          },
          (theme) => ({
            '&::before': {
              content: '""',
              display: 'block',
              position: 'absolute',
              zIndex: -1,
              inset: 0,
              backgroundColor: theme.palette.background.default,
              backgroundImage: `radial-gradient(ellipse at 60% 40%, ${theme.palette.primary.main}22 0%, transparent 70%)`,
              backgroundRepeat: 'no-repeat',
            },
          }),
        ]}
      >
        <Stack
          direction={{ xs: 'column-reverse', md: 'row' }}
          sx={{
            justifyContent: 'center',
            gap: { xs: 4, sm: 12 },
            p: { xs: 3, sm: 4 },
            py: { xs: 5, sm: 4 },
            m: 'auto',
            maxWidth: 1200,
          }}
        >
          {/* Left Side - Project Description */}
          <Box
            sx={{
              display: 'flex',
              flexDirection: 'column',
              justifyContent: 'center',
              maxWidth: 500,
            }}
          >
            <Box component="img" src={logo} alt="CitSci Sort" sx={{ maxHeight: 120, maxWidth: 400, width: 'auto', height: 'auto', mb: 2, display: 'block', objectFit: 'contain', alignSelf: 'flex-start' }} />
            <Typography variant="h6" sx={{ mb: 4, opacity: 0.8 }}>
              Classifying Citizen Science Research
            </Typography>
            <Typography variant="body1" sx={{ mb: 2, lineHeight: 1.8, opacity: 0.9 }}>
              Classify scientific abstracts and contribute to mapping the global landscape
              of citizen science research. Every decision you make adds to a collective
              picture of how citizen science shapes academic literature.
            </Typography>
            <Typography variant="body1" sx={{ lineHeight: 1.8, opacity: 0.9 }}>
              Be part of a growing community of researchers and volunteers working together
              to build the most comprehensive database of citizen science publications
              to date.
            </Typography>
            <Box sx={{ mt: 3 }}>
              <Button component={RouterLink} to="/about" variant="outlined" size="small">
                Learn more
              </Button>
            </Box>
          </Box>

          {/* Right Side — where new accounts come from now */}
          <Paper
            elevation={3}
            sx={{
              p: 4,
              width: '100%',
              maxWidth: 450,
              display: 'flex',
              flexDirection: 'column',
              gap: 2,
            }}
          >
            <Typography component="h1" variant="h5" align="center" gutterBottom>
              Sign Up
            </Typography>

            {ibercivisAvailable ? (
              <>
                <Typography variant="body2" sx={{ lineHeight: 1.7 }}>
                  New accounts are made with an Ibercivis account, which signs you in to
                  every Ibercivis project. You will be taken there and brought back here.
                </Typography>

                <IbercivisSignInButton />
              </>
            ) : (
              <Typography variant="body2" sx={{ lineHeight: 1.7 }}>
                New accounts cannot be created here at the moment.
              </Typography>
            )}

            <Box sx={{ textAlign: 'center', display: 'flex', flexDirection: 'column', gap: 1, mt: 1 }}>
              <Link component={RouterLink} to="/login" variant="body2">
                Already have an account? Sign in
              </Link>
              <Typography variant="caption" color="text.secondary">
                Read the{' '}
                <Link component={RouterLink} to="/about?tab=terms" target="_blank" underline="hover">Terms of Use</Link>
                {' '}and the{' '}
                <Link component={RouterLink} to="/about?tab=privacy" target="_blank" underline="hover">Privacy Policy</Link>.
              </Typography>
            </Box>
          </Paper>
        </Stack>
      </Stack>
    </>
  );
};

export default Register;
