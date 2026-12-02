import { initializeApp } from 'firebase/app';
import { getAuth } from 'firebase/auth';

// For Firebase JS SDK v7.20.0 and later, measurementId is optional
const firebaseConfig = {
  apiKey: import.meta.env.VITE_FIREBASE_API_KEY || "AIzaSyAJ1-NIBeGMg0R2Uv1DnmFRH_84g7bJhj8",
  authDomain: import.meta.env.VITE_FIREBASE_AUTH_DOMAIN || "smart-attendance-system-fd24c.firebaseapp.com",
  projectId: import.meta.env.VITE_FIREBASE_PROJECT_ID || "smart-attendance-system-fd24c",
  storageBucket: import.meta.env.VITE_FIREBASE_STORAGE_BUCKET || "smart-attendance-system-fd24c.firebasestorage.app",
  messagingSenderId: import.meta.env.VITE_FIREBASE_MESSAGING_SENDER_ID || "1014574098517",
  appId: import.meta.env.VITE_FIREBASE_APP_ID || "1:1014574098517:web:236435c050b1255a5f0cdc",
  measurementId: import.meta.env.VITE_FIREBASE_MEASUREMENT_ID || "G-X3QSFV02RN",
};

const app = initializeApp(firebaseConfig);

export const auth = getAuth(app);
export default app;
