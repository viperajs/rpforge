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
  // The chat is an app-style page: exactly one viewport tall, its thread and
  // sidebar scrolling inside. Sized by flex rather than a guessed navbar
  // height, so the email-verification banner and every navbar breakpoint fit.
  const chat = pathname === '/scriptforge';
  return (
    <div className={chat ? 'h-dvh flex flex-col overflow-hidden' : 'min-h-screen flex flex-col'}>
      <Navbar />
      <main className={chat ? 'flex-1 min-h-0 flex flex-col relative z-10' : 'flex-1 relative z-10'}>
        <EmailVerification key={pathname} compact={pathname !== '/dashboard'} />{children}
      </main>
      {!hideFooter && !chat && <Footer />}
    </div>
  );
}
