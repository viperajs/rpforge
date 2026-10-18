import { ReactNode } from 'react';
import Navbar from './Navbar';
import Footer from './Footer';
import EmailVerification from './EmailVerification';
import { HalloweenBanner } from './Halloween';
import { useLocation } from 'react-router-dom';
import { frameClasses } from '../lib/frame';

export default function Layout({ children }: { children: ReactNode }) {
  const { pathname } = useLocation();
  // The chat is one viewport tall; main is never a stacking context (lib/frame.ts).
  const frame = frameClasses(pathname);
  return (
    <div className={frame.frame}>
      <Navbar />
      <HalloweenBanner />
      <main className={frame.main}>
        <EmailVerification key={pathname} />
        {children}
      </main>
      {frame.footer && <Footer />}
    </div>
  );
}
