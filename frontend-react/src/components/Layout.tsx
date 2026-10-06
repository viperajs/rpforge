import { ReactNode } from 'react';
import Navbar from './Navbar';
import Footer from './Footer';
import EmailVerification from './EmailVerification';
import { useLocation } from 'react-router-dom';

export default function Layout({ children }: { children: ReactNode }) {
  const { pathname } = useLocation();
  return (
    <div className="min-h-screen flex flex-col">
      <Navbar />
      <main className="flex-1 relative z-10">
        <EmailVerification key={pathname} compact={pathname !== '/dashboard'} />
        {children}
      </main>
      <Footer />
    </div>
  );
}
