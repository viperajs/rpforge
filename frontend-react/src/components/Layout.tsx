import { ReactNode } from 'react';
import Navbar from './Navbar';
import Footer from './Footer';
import EmailVerification from './EmailVerification';
import { useLocation } from 'react-router-dom';

export default function Layout({
  children,
  hideFooter = false,
}: {
  children: ReactNode;
  hideFooter?: boolean;
}) {
  const { pathname } = useLocation();
  return (
    <div className="min-h-screen flex flex-col">
      <Navbar />
      <main className="flex-1 relative z-10"><EmailVerification key={pathname} compact={pathname !== '/dashboard'} />{children}</main>
      {!hideFooter && pathname !== '/scriptforge' && <Footer />}
    </div>
  );
}
