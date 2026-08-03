/* ==========================================================================
   TACIT — Clerk appearance theme
   Makes Clerk's <SignIn/>, <SignUp/>, <UserButton/> render in the Tacit brand
   (deep space + signal blue) instead of the default purple. Reference design:
   ../Tacit Sign-In.dc.html

   Usage (React):
     import { ClerkProvider, SignIn } from '@clerk/clerk-react'
     import { tacitClerkAppearance } from './clerk-appearance'

     // App-wide:
     <ClerkProvider appearance={tacitClerkAppearance} ...>

     // Self-hosted sign-in route (recommended — keeps users on www.trytacit.app):
     <SignIn appearance={tacitClerkAppearance} routing="path" path="/sign-in" />

   Also set these in the Clerk Dashboard so the hosted account portal matches:
     - Brand color / primary: #3E8EFF
     - Logo: assets/tacit-mark.svg  (or TACIT-mark-dark.png)
     - Dark theme background: #0A0F1C
   ========================================================================== */

const BLUE = '#3E8EFF';
const BLUE_BRIGHT = '#6BAEFF';
const INK = '#05070E';
const CARD = '#0A0F1C';
const FIELD = '#080B14';
const CREAM = '#DCE6F5';
const CREAM_HI = '#EEF4FF';
const MUTED = '#8C9AB2';
const FAINT = '#6A7689';
const HAIRLINE = 'rgba(191,220,255,0.16)';

export const tacitClerkAppearance = {
  variables: {
    colorPrimary: BLUE,
    colorBackground: CARD,
    colorText: CREAM,
    colorTextSecondary: MUTED,
    colorInputBackground: FIELD,
    colorInputText: CREAM,
    colorDanger: '#C4643C',
    colorSuccess: '#34C6D8',
    borderRadius: '3px',
    fontFamily: '"Hanken Grotesk", system-ui, sans-serif',
    fontFamilyButtons: '"IBM Plex Mono", ui-monospace, monospace',
  },
  elements: {
    rootBox: { width: '100%' },
    card: {
      backgroundColor: CARD,
      border: `1px solid ${HAIRLINE}`,
      borderRadius: '8px',
      boxShadow: '0 30px 70px rgba(0,0,0,0.55)',
    },
    headerTitle: {
      fontFamily: '"Newsreader", Georgia, serif',
      fontWeight: 500,
      color: CREAM_HI,
      fontSize: '27px',
    },
    headerSubtitle: { color: MUTED },

    socialButtonsBlockButton: {
      backgroundColor: 'transparent',
      border: `1px solid ${HAIRLINE}`,
      color: CREAM,
      '&:hover': { backgroundColor: 'rgba(191,220,255,0.04)', border: '1px solid rgba(191,220,255,0.34)' },
    },
    dividerLine: { backgroundColor: 'rgba(191,220,255,0.12)' },
    dividerText: {
      fontFamily: '"IBM Plex Mono", monospace',
      textTransform: 'uppercase',
      letterSpacing: '0.1em',
      color: FAINT,
      fontSize: '11px',
    },

    formFieldLabel: {
      fontFamily: '"IBM Plex Mono", monospace',
      textTransform: 'uppercase',
      letterSpacing: '0.1em',
      fontSize: '11px',
      color: MUTED,
    },
    formFieldInput: {
      backgroundColor: FIELD,
      border: `1px solid ${HAIRLINE}`,
      color: CREAM,
      '&:focus': { border: `1px solid ${BLUE}`, boxShadow: 'none' },
    },

    formButtonPrimary: {
      backgroundColor: BLUE,
      color: '#04070E',
      fontFamily: '"IBM Plex Mono", monospace',
      letterSpacing: '0.03em',
      textTransform: 'none',
      border: 'none',
      '&:hover': { backgroundColor: BLUE_BRIGHT },
      '&:focus': { backgroundColor: BLUE_BRIGHT },
    },

    footer: { backgroundColor: CARD },
    footerActionText: { color: MUTED },
    footerActionLink: { color: BLUE, fontWeight: 600, '&:hover': { color: BLUE_BRIGHT } },

    logoBox: { height: '34px' },
    badge: { color: FAINT },
  },
  layout: {
    socialButtonsPlacement: 'top',
    logoImageUrl: '/assets/tacit-mark.svg',
    showOptionalFields: true,
  },
};

export default tacitClerkAppearance;
